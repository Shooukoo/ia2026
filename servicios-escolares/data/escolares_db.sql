-- =====================================================================
-- Servicios escolares: esquema, vista y datos de prueba
-- =====================================================================

-- ---------------------------------------------------------------------
-- Tablas
-- ---------------------------------------------------------------------

create table alumnos (
    numero_control text primary key,
    nombre         text not null,
    carrera        text not null,
    semestre       int  not null check (semestre between 1 and 12)
);

create table materias (
    clave             text primary key,
    nombre            text not null,
    creditos          int  not null,
    semestre_sugerido int
);

create table inscripciones (
    id             bigint generated always as identity primary key,
    numero_control text not null references alumnos (numero_control),
    clave_materia  text not null references materias (clave),
    periodo        text not null,                                  -- '2025-1', '2025-2'
    calificacion   int check (calificacion between 0 and 100),     -- null = en curso
    oportunidad    text not null default 'ordinario'
                   check (oportunidad in ('ordinario', 'repeticion', 'especial')),
    unique (numero_control, clave_materia, periodo)
);

create table solicitudes (
    id             bigint generated always as identity primary key,
    numero_control text not null references alumnos (numero_control),
    tipo           text not null check (tipo in
                   ('revision_calificacion', 'constancia_estudios', 'baja_materia', 'asesoria')),
    clave_materia  text references materias (clave),
    motivo         text not null,
    estado         text not null default 'pendiente',
    creado_en      timestamptz default now()
);

-- ---------------------------------------------------------------------
-- Vista: resumen académico por alumno (joins + agregados)
-- ---------------------------------------------------------------------

create view v_resumen_academico as
select
    a.numero_control,
    a.nombre,
    a.carrera,
    a.semestre,
    round(avg(i.calificacion) filter (where i.calificacion >= 70), 2) as promedio_aprobadas,
    coalesce(sum(m.creditos) filter (where i.calificacion >= 70), 0)  as creditos_aprobados,
    count(i.id) filter (where i.calificacion < 70)                    as reprobaciones,
    count(i.id) filter (where i.calificacion is null)                 as materias_en_curso
from alumnos a
left join inscripciones i on i.numero_control = a.numero_control
left join materias m      on m.clave = i.clave_materia
group by a.numero_control;

-- ---------------------------------------------------------------------
-- Datos de prueba
-- ---------------------------------------------------------------------

insert into alumnos values
    ('22340101', 'Ana López Méndez',    'ISC', 7),
    ('22340102', 'Luis Ramírez Ochoa',  'ISC', 5);

insert into materias values
    ('PRG-01', 'Fundamentos de Programación',          5, 1),
    ('POO-02', 'Programación Orientada a Objetos',     5, 2),
    ('EDD-03', 'Estructuras de Datos',                 5, 3),
    ('BDD-04', 'Fundamentos de Bases de Datos',        5, 4),
    ('IAR-07', 'Inteligencia Artificial',              4, 7);

insert into inscripciones (numero_control, clave_materia, periodo, calificacion, oportunidad) values
    ('22340101', 'PRG-01', '2023-1', 92,   'ordinario'),
    ('22340101', 'POO-02', '2023-2', 85,   'ordinario'),
    ('22340101', 'EDD-03', '2024-1', 64,   'ordinario'),
    ('22340101', 'EDD-03', '2024-2', 78,   'repeticion'),
    ('22340101', 'BDD-04', '2024-2', 88,   'ordinario'),
    ('22340101', 'IAR-07', '2026-2', null, 'ordinario'),
    ('22340102', 'PRG-01', '2024-2', 75,   'ordinario'),
    ('22340102', 'POO-02', '2025-1', 58,   'ordinario'),
    ('22340102', 'POO-02', '2025-2', 66,   'repeticion'),
    ('22340102', 'EDD-03', '2026-1', 81,   'ordinario');
