# Community setup

Apply schema.sql to a new Supabase project. Enable GitHub OAuth in the Supabase dashboard. Register the Supabase callback URL with the GitHub OAuth application. Add the exact site URL to the Supabase redirect allowlist.

Only Project URL and the public publishable/anon key belong in web/community.json. Never use a service_role key, OAuth secret or OpenAI key in the frontend. RLS is mandatory before exposing the public configuration.

Insert approved arXiv identifiers into public.papers from a trusted server. The frontend can only vote on catalog entries. Approval of a submission must also add the paper to the crawler catalog and rebuild the public site. Moderation is currently performed in the database dashboard.

Run security checks in a disposable Supabase project before public launch: anonymous writes rejected, cross-user writes rejected, duplicate vote rejected, cancel/retry idempotent, submission status escalation rejected, public counts contain no voter identity.

Public abuse controls and submission rate limits should be configured before opening registration. No project is provisioned or public service enabled by this repository.
