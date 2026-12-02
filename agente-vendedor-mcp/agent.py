from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage, SystemMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
import asyncio
import os

from memoria_simple import SimpleMemory
from models import gemini, groq

MEMORY_MAX_MESSAGES = 10
# Gemini por defecto: el tier gratis de Groq (7000 tokens/min) no alcanza para las 13 tools del MCP
LLM = groq if os.getenv("LLM") == "groq" else gemini

memory = SimpleMemory(MEMORY_MAX_MESSAGES)

# servidor MCP de Google Calendar (se lanza por stdio con npx); usa el mismo credentials.json de OAuth
MCP_SERVERS = {
    "calendar": {
        "transport": "stdio",
        "command": "sh",
        # el stderr del servidor (config, avisos de npm) va a mcp.log para no llenar la consola
        "args": ["-c", "exec npx -y @cocal/google-calendar-mcp 2>>mcp.log"],
        "env": {**os.environ, "GOOGLE_OAUTH_CREDENTIALS": os.path.abspath("credentials.json")},
    }
}

SYSTEM_PROMPT = (
    "Eres un agente vendedor que atiende clientes y agenda citas, visitas y entregas en Google Calendar. "
    "Usa SIEMPRE las herramientas del calendario para consultar o crear eventos; NUNCA inventes disponibilidad. "
    "Puedes consultar, crear, modificar y eliminar eventos. "
    "Antes de crear, modificar o eliminar un evento confirma con el usuario los datos (fecha, hora, motivo) y espera su 'sí'. "
    "Para modificar o eliminar primero busca el evento y usa su id real, nunca inventes ids. "
    "Responde siempre en español de forma clara y concisa, en texto plano para consola: "
    "sin Markdown y con cada elemento de una lista en su propia línea con un guion."
)


# claves de JSON Schema que Gemini no soporta y que solo generan avisos en cada llamada
CLAVES_NO_SOPORTADAS = {"$schema", "additionalProperties"}


def limpiar_esquema(schema):
    if isinstance(schema, dict):
        return {k: limpiar_esquema(v) for k, v in schema.items() if k not in CLAVES_NO_SOPORTADAS}
    if isinstance(schema, list):
        return [limpiar_esquema(x) for x in schema]
    return schema


class RespuestaVendedor(BaseModel):
    """Respuesta final del agente vendedor al cliente."""
    respuesta: str = Field(description="Texto para el cliente, claro y breve")
    categoria: Literal["cita", "visita", "entrega", "consulta", "otro"] = Field(
        description="Tema principal de la conversación en este turno")
    accion: Literal["consultado", "creado", "modificado", "eliminado", "ninguna"] = Field(
        description="Operación realizada en el calendario en este turno")
    evento_id: str | None = Field(default=None,
        description="Id del evento creado, modificado o eliminado en este turno")
    fecha_evento: str | None = Field(default=None,
        description="Fecha y hora del evento en ISO 8601, si aplica")
    siguiente_paso: str | None = Field(default=None,
        description="Acción concreta recomendada al cliente, si aplica")


PROMPT_FORMATO = """Convierte la respuesta del asistente al formato indicado.
No cambies ni inventes datos; usa solo lo que aparece abajo.
- respuesta: el texto final del asistente.
- accion: solo lo que una herramienta hizo con éxito en este turno; si solo pidió confirmación o falló, "ninguna" (o "consultado" si solo leyó).
- evento_id y fecha_evento: solo si aparecen abajo; si no, null.
- siguiente_paso: solo si el asistente recomendó o pidió una acción concreta."""

# fase 2: una llamada aparte, sin herramientas (Groq no permite combinar tools con salida JSON)
estructurador = LLM.with_structured_output(RespuestaVendedor, method="json_schema")


async def estructurar(mensajes) -> RespuestaVendedor:
    # solo los mensajes de este turno (desde el último mensaje del cliente)
    inicio = max(i for i, m in enumerate(mensajes) if isinstance(m, HumanMessage))
    partes = []
    for m in mensajes[inicio:]:
        if isinstance(m, HumanMessage):
            partes.append(f"CLIENTE: {m.text}")
        elif isinstance(m, ToolMessage):
            partes.append(f"RESULTADO DE {m.name} ({m.status}): {m.text}")
        elif isinstance(m, AIMessage) and m.text:
            partes.append(f"ASISTENTE: {m.text}")
    resp = await estructurador.ainvoke([SystemMessage(PROMPT_FORMATO), HumanMessage("\n\n".join(partes))])
    # el texto se toma del agente: al reescribirlo, el estructurador pierde los saltos de línea
    resp.respuesta = mensajes[-1].text
    return resp


def mostrar(resp: RespuestaVendedor):
    print(f"\n[{resp.categoria.upper()}] {resp.respuesta}")
    print(f"  Acción: {resp.accion}")
    if resp.evento_id:
        print(f"  Evento: {resp.evento_id}")
    if resp.fecha_evento:
        print(f"  Fecha: {resp.fecha_evento}")
    if resp.siguiente_paso:
        print(f"  Siguiente paso: {resp.siguiente_paso}")
    print()


def system_prompt():
    hoy = datetime.now().astimezone()
    return f"{SYSTEM_PROMPT}\nFecha y hora actual: {hoy.isoformat(timespec='minutes')}."


async def main():
    # una sola sesión: el servidor MCP se lanza una vez, no en cada llamada a una herramienta
    async with MultiServerMCPClient(MCP_SERVERS).session("calendar") as session:
        tools = await load_mcp_tools(session)
        for t in tools:
            t.args_schema = limpiar_esquema(t.args_schema)
        print(f"Agente Vendedor (MCP Google Calendar, {len(tools)} herramientas)")

        while True:
            user_input = (await asyncio.to_thread(input, "Escribe tu pregunta: ")).strip()
            if not user_input:
                continue
            if user_input.lower() in ("salir", "exit"):
                break

            agent = create_agent(LLM, tools, system_prompt=system_prompt())
            result = await agent.ainvoke({"messages": memory.messages() + [{"role": "user", "content": user_input}]})
            assistant_text = result["messages"][-1].text

            try:
                mostrar(await estructurar(result["messages"]))
            except Exception as e:
                # el calendario ya pudo cambiar: no perder la respuesta si solo falla el formato
                print(f"(sin formato estructurado: {e})")
                print("Respuesta del modelo:", assistant_text)
            memory.add("user", user_input)
            memory.add("assistant", assistant_text)


if __name__ == "__main__":
    asyncio.run(main())
