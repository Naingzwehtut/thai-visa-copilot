# Roadmap

Planned work, roughly in priority order. Each item is sized to be one small PR.

## Agent
- [ ] Stream replies to the UI token by token (server-sent events)
- [ ] Remember the applicant profile across turns so the user isn't asked twice
- [ ] Add a `compare_visas` tool that puts two or three visas side by side
- [ ] Add multilingual replies (Thai, Burmese, Chinese) with a language detector

## Knowledge
- [ ] Add a script that flags articles not reviewed in 90+ days
- [ ] Add articles: Non-O for parents of Thai children, SMART visa, volunteer visa
- [ ] Try hybrid retrieval (BM25 + embeddings) and compare with the retrieval eval

## Product
- [ ] Upload a passport or bank statement and extract fields (vision)
- [ ] Send the handoff ticket to a real helpdesk (email or a webhook)
- [ ] Generate a downloadable PDF application checklist

## Engineering
- [ ] Move sessions to Redis with a TTL
- [ ] Rate-limit `/api/chat` per IP
- [ ] Add an LLM-graded rubric to the agent eval for tone and correctness
- [ ] Deploy to Fly.io or Render with a public demo link
