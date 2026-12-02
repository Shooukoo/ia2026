create extension if not exists vector;

create table if not exists documents (
  id uuid primary key default gen_random_uuid(),
  content text not null,
  metadata jsonb not null default '{}',
  embedding vector(768) not null
);

create index if not exists documents_embedding_idx
  on documents using hnsw (embedding vector_cosine_ops);
-- acelera el filtro metadata @> filter
create index if not exists documents_metadata_idx
  on documents using gin (metadata jsonb_path_ops);

-- Sin policies: solo service_role (que ignora RLS) puede leer/escribir.
alter table documents enable row level security;

create or replace function match_documents (
  query_embedding vector(768),
  match_count int default 4,
  filter jsonb default '{}'
) returns table (id uuid, content text, metadata jsonb, similarity float)
language sql stable
set search_path = public, extensions
as $$
  select d.id, d.content, d.metadata, 1 - (d.embedding <=> query_embedding) as similarity
  from documents d
  where d.metadata @> filter
  order by d.embedding <=> query_embedding
  limit match_count;
$$;
