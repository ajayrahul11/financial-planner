# Alex — Agentic Learning Equities eXplainer

**A multi-agent, serverless SaaS financial planning platform on AWS.** Users track investment portfolios, and a team of specialised AI agents analyses them: classifying instruments, writing reports, generating charts and projecting retirement income. The agents are grounded in fresh market research held in a vector knowledge base (RAG).

![Alex](assets/alex.png)

## Architecture documentation

| Document | What it covers |
|----------|----------------|
| [Full-stack architecture](docs/architecture.md) | AWS services, ingestion/RAG pipeline, API Gateway, Lambda, App Runner/Lambda researcher, SageMaker, S3 Vectors, scheduling, cost and security |
| [Agent architecture](docs/agent_architecture.md) | Agent roles, collaboration patterns, sequence diagrams, data flow and design principles |

## Highlights

- **Multi-agent orchestration**: five specialised agents plus an autonomous researcher, coordinated by an orchestrator agent.
- **Agentic building blocks**: OpenAI Agents SDK (`Agent`, `Runner`, `trace`, `@function_tool`, typed run context), MCP (Playwright browser server), structured outputs, tool calling, LLM-as-a-judge.
- **Model-agnostic LLM layer**: LiteLLM routing to AWS Bedrock, so models can be swapped through configuration only.
- **RAG on S3 Vectors**: SageMaker Serverless embeddings (all-MiniLM-L6-v2, 384 dimensions) stored in S3 Vectors, queried by agents at analysis time.
- **Event-driven and serverless**: SQS, Lambda, EventBridge Scheduler, Aurora Serverless v2 (Data API), API Gateway, CloudFront.
- **Full-stack**: Next.js 15 (Pages Router), React 19, Tailwind 4, Recharts, Clerk authentication, FastAPI on Lambda.
- **Infrastructure as Code**: independent Terraform stacks per layer, deployable and destroyable individually.
- **Observability**: LangFuse tracing of every agent run, CloudWatch dashboards for model usage and agent performance.

## System overview

```
                         ┌────────────────────────────── Knowledge base (RAG) ──────────────────────────────┐
 EventBridge Scheduler → Scheduler Lambda → Researcher agent (Playwright MCP) → Ingest API → SageMaker → S3 Vectors
                                                                                                           │
 Browser (Next.js + Clerk) → CloudFront → API Gateway → FastAPI Lambda → SQS ──► Planner (orchestrator) ◄───┘ retrieval
                                                │                                 │
                                                ▼                                 ├─► Tagger      (classify unknown instruments)
                                         Aurora Serverless v2  ◄── results ───────├─► Reporter    (markdown report + judge)
                                           (Data API)                             ├─► Charter     (chart JSON)
                                                                                  └─► Retirement  (Monte Carlo projections)
```

See the [architecture docs](docs/architecture.md) for the detailed Mermaid diagrams.

## The agents: roles, responsibilities and interaction

Every agent is an independent Lambda function built with the OpenAI Agents SDK. An agent uses either structured outputs or tools, never both, which is a LiteLLM-on-Bedrock constraint the design respects.

| Agent | Responsibility | Technique | Output |
|-------|----------------|-----------|--------|
| **Planner** (orchestrator) | Receives analysis jobs from SQS, updates job status, finds instruments missing reference data, refreshes prices, decides which specialists to invoke and compiles the outcome | Tool calling: `invoke_reporter`, `invoke_charter`, `invoke_retirement`, typed `PlannerContext` | Job state in Aurora |
| **Tagger** | Classifies instruments by asset class, region and sector | Structured output (Pydantic) with validators that enforce allocations summing to 100%, plus retry with backoff on rate limits | Instrument reference data |
| **Reporter** | Writes the portfolio narrative: diversification, risk, concentration, recommendations | Tool calling: `get_market_insights` retrieves context from the vector store (RAG); an LLM judge scores the result | Markdown report |
| **Charter** | Turns holdings into allocation visualisations (asset class, region, sector) | Portfolio analysis helper plus JSON generation | Recharts-ready chart JSON |
| **Retirement** | Projects retirement income and sustainability | Monte Carlo simulation and projection tools | Projections and charts |
| **Researcher** | Autonomously browses financial sites, picks a current topic, writes analysis and stores it in the knowledge base | MCP (Playwright) browsing, `ingest_financial_document` tool, up to 30 turns | Vectorised research documents |

### How they interact

1. A user requests an analysis in the UI. The API creates a **job** in Aurora and enqueues it on **SQS**.
2. The **Planner** picks the job up and marks it `running`.
3. It checks the user's holdings for instruments with no reference data and calls the **Tagger** for them. Live prices are refreshed from Polygon.
4. The Planner invokes the **Reporter**, **Charter** and **Retirement** agents. Their results are written to the job record.
5. The Reporter queries the knowledge base for context on the user's holdings and has its output scored by the judge before it is saved.
6. The job is marked `completed` (or `failed` with an error message), and the UI shows the report, charts and projections.

The **Researcher** is not orchestrated by the Planner. It runs on its own schedule and only communicates with the rest of the system through the shared knowledge base. This is what lets agents be added, removed or fail independently.

## RAG pipeline and data freshness

```
Researcher agent ─► Ingest API (API key) ─► Ingest Lambda ─► SageMaker Serverless (embedding) ─► S3 Vectors
                                                                                                    ▲
Reporter agent ─► embed query (SageMaker) ─► query_vectors (top-k, with metadata) ───────────────────┘
```

- **Ingestion**: research text is sent to the ingest endpoint, embedded as a 384-dimension vector and stored in S3 Vectors with the original text, a UTC timestamp and any extra metadata (for example company name).
- **Retrieval**: when the Reporter analyses a portfolio, it builds a query from the user's top symbols, embeds it with the same model and runs a top-k similarity search. The matching snippets are injected into the agent's context.
- **Keeping the knowledge current**: an **EventBridge Scheduler** triggers a scheduler Lambda that calls the Researcher. Each run browses live financial news and ingests a new document, so the knowledge base keeps growing with timestamped content. The schedule interval is a Terraform setting and can be switched off to save cost.
- **Prices**: instrument prices are refreshed from Polygon.io at the start of every analysis job, so valuations do not rely on stale data.
- **Graceful degradation**: if retrieval fails, the Reporter carries on with a standard analysis instead of failing the job.

## Security

- **Authentication**: Clerk JWT verification on every API route (`ClerkHTTPBearer`); the user ID comes from the verified token, never from the request body.
- **Authorisation and tenant isolation**: every account, position and job lookup checks ownership and returns `403`/`404` otherwise; all data is keyed by `clerk_user_id`.
- **API protection**: the ingest API requires an API key with a usage plan (monthly quota and rate/burst throttling); CORS is restricted to localhost and the CloudFront domain.
- **Transport and storage**: HTTPS-only CloudFront and API origins; the S3 Vectors bucket is encrypted at rest and blocks public access.
- **Secrets and credentials**: database credentials are generated by Terraform (`random_password`) and kept in AWS Secrets Manager; Lambdas read them at runtime. Secrets, `.tfvars` and state files are git-ignored.
- **Least-privilege IAM**: a dedicated role per service with scoped policies for Bedrock, SQS, Aurora Data API and Secrets Manager.
- **No VPC plumbing for the database**: Aurora is reached through the Data API with IAM, rather than open network paths.
- **Safe error handling**: central FastAPI handlers map validation and server errors to user-friendly responses without leaking internals.

## Guardrails and output quality

- **LLM-as-a-judge**: a separate Judge agent scores each generated report (0–100) with written feedback. Scores below the threshold replace the output with a safe fallback message instead of showing a poor report. Scores and feedback are attached to the LangFuse trace.
- **Schema validation**: the Tagger uses Pydantic structured outputs with validators, so allocations must sum to 100% or the result is rejected and retried.
- **Bounded agents**: every `Runner.run` has a `max_turns` limit, and Lambda timeouts cap each agent run. Oversized tool outputs are truncated before reaching the model so context windows are not blown.
- **Resilient orchestration**: SQS with a dead-letter queue and a visibility timeout matched to the Planner timeout; job status moves through `running`, `completed` or `failed`; retries with backoff handle Bedrock rate limits.
- **Grounding**: reports can draw on retrieved research rather than relying only on model memory.

## Cost optimisation

- **S3 Vectors** instead of OpenSearch for vector storage, roughly 90% cheaper.
- **SageMaker Serverless** for embeddings: pay per request, scales to zero.
- **Aurora Serverless v2** with a 0.5–1 ACU range and the Data API (no NAT gateways or connection pools).
- **Lambda and SQS** for the agents: no idle compute, and 1-day message retention with 7-day log retention.
- **Right-sized agents**: more memory only for the Planner (2 GB), 1 GB for the other agents.
- **Efficient models**: Amazon Nova Pro on Bedrock via inference profiles, rather than higher-cost models with strict rate limits.
- **Schedulable research**: the EventBridge schedule is optional and its interval is configurable.
- **Independent Terraform stacks**: expensive parts such as Aurora can be destroyed on their own between sessions.
- **Monitoring**: CloudWatch dashboards for AI model usage and agent performance to catch cost and latency drift.

## Repository layout

```
backend/     Agent Lambdas (planner, tagger, reporter, charter, retirement), researcher,
             ingest, scheduler, database library and FastAPI API (each a uv project)
frontend/    Next.js (Pages Router) app with Clerk auth, Recharts dashboards
terraform/   Independent stacks: 2_sagemaker, 3_ingestion, 4_researcher, 5_database,
             6_agents, 7_frontend, 8_enterprise
scripts/     Local run, deploy and destroy helpers
docs/        Architecture documentation
```

## Tech stack

Python (uv), OpenAI Agents SDK, LiteLLM, AWS Bedrock, SageMaker, S3 Vectors, Aurora Serverless v2, SQS, Lambda, EventBridge, API Gateway, CloudFront, S3, Secrets Manager, CloudWatch, Terraform, Docker, FastAPI, Next.js 15, React 19, TypeScript, Tailwind CSS, Recharts, Clerk, LangFuse.

## Getting started

1. Configure AWS credentials and copy `.env.example` to `.env`.
2. In each `terraform/*` directory, copy `terraform.tfvars.example` to `terraform.tfvars` and fill in the values.
3. Deploy the stacks in order (`2_sagemaker` through `8_enterprise`) with `terraform apply`.
4. Package the Lambdas with `backend/package_docker.py` (Docker required) and deploy the frontend with `scripts/deploy.py`.
5. Run locally with `scripts/run_local.py`.

Each agent folder includes `test_simple.py` (local, mocked) and `test_full.py` (deployed) for testing.
