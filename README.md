# Intelligent Service Request and Provider Matching Platform

An intelligent matching platform designed to connect customers with qualified service providers based on structured needs, contextual priorities, and deterministic multi-criteria evaluation.

Developed as a Bachelor's Thesis project (**GM186Q**) at the **University of Dunaújváros**, Institute of Information Technology (Computer Science Engineering BSc) by **Bhavik Parmar**.

---

## 📖 About the Project

In traditional service marketplaces, finding the right service professional is difficult. Customers often struggle to articulate technical details in natural language, while keyword search and basic category filters fail to account for situational constraints such as urgent availability, geographic proximity, and nuanced skill requirements.

This platform bridges that gap by decoupling natural-language understanding from candidate scoring:

1. **AI-Assisted Request Refinement**: Customers describe their needs in plain text. A specialized AI agent identifies ambiguities or missing parameters (e.g., location, delivery mode, time window, budget, experience preferences) and interactively guides the customer through clarification questions until a complete **Structured Request Profile** is produced.
2. **AI-Assisted Provider Onboarding**: Service providers describe their background and expertise in free-form text. The system automatically extracts verified service capabilities, years of experience, and specific skills into a structured **Provider Matching Profile**.
3. **Controlled Taxonomy & Schema Governance**: Dynamic requests and capabilities map to a shared canonical parameter registry and hierarchical service taxonomy with built-in schema review and approval workflows.
4. **Context-Aware Weight Generation**: Rather than using static evaluation weights, an AI agent analyzes customer priorities and request context to generate normalized importance weights ($\sum w_k = 100$) for applicable criteria (e.g., prioritizing distance and availability for emergency repairs, or skills and experience for consulting).
5. **Deterministic Multi-Stage Matching Engine**: Candidate evaluation is strictly deterministic (no LLM hallucination in rankings). It executes:
   - **Candidate Retrieval**: Fetches active providers offering the requested service.
   - **Hard Eligibility Filtering**: Enforces strict constraints (active status, exact service type, delivery mode compatibility, and Haversine distance radius + 10 km buffer).
   - **Conditional Soft Shortlisting**: Shrinks candidate pool to 5–10 providers if needed based on availability and required skills.
   - **Suitability Scoring**: Evaluates individual factor scores (skills, experience, reputation, budget, distance, availability) normalized to 0–100.
   - **Final Ranking & Evidence Coverage**: Calculates aggregated suitability score $S(p, r)$ and evidence coverage $C(p, r)$, outputting ranked candidates alongside human-readable templated explanations.
6. **Booking & Structured Reviews**: Supports the end-to-end booking lifecycle (`in_progress` &rarr; `awaiting_customer_confirmation` &rarr; `completed`) and extracts structured review aspects (e.g., punctuality, workmanship quality, communication) that feed back into provider reputation.

For full academic details, design specifications, and evaluation results, refer to the complete thesis document: [`Thesis_GM186Q.pdf`](./Thesis_GM186Q.pdf).

---

## 🛠️ Tech Stack

- **Frontend**: [Next.js](https://nextjs.org/) (App Router), React, TypeScript, Tailwind CSS, MapLibre GL, Geoapify API, Framer Motion
- **Backend**: [FastAPI](https://fastapi.tiangolo.com/), Python 3.12, Pydantic, APScheduler
- **AI / LLM Engine**: Google Gemini API (`gemini-2.5-flash` / `gemini-3.1-flash-lite`) or Groq (`openai/gpt-oss-120b`)
- **Database & Auth**: [Supabase](https://supabase.com/) (PostgreSQL with JSONB, Supabase Auth)
- **Deployment**: Render (Backend) & Vercel / Custom Domain (Frontend)

---

## 📂 Project Structure

```text
Thesis/
├── ai-engine/                  # Specialized AI agents and workflow orchestration
│   ├── agents/                 # Agent implementations (prompts, LLM client, parsers)
│   │   ├── context_aware_weight_generation_agent.py
│   │   ├── refinement_agent.py
│   │   ├── provider_capabilities_agent.py
│   │   ├── review_structuring_agent.py
│   │   ├── schema_review_agent.py
│   │   ├── skill_extraction_agent.py
│   │   └── skill_approval_agent.py
│   ├── context/                # Context caching and scheduled refresh from DB
│   └── workflow/               # Orchestrators for refinement, schema approval, capabilities
├── backend/                    # Core REST API server & deterministic matching engine
│   ├── Algorithm/              # 7-stage deterministic provider matching pipeline
│   │   ├── step1_candidate_retrieval.py
│   │   ├── step2_eligibility.py
│   │   ├── step3_suitability.py
│   │   ├── step4_context_aware_weights.py
│   │   ├── pipeline.py
│   │   └── matching_scores/    # Factor scoring (skills, location, availability, budget, etc.)
│   ├── database.py             # Supabase & PostgreSQL client connection
│   ├── models.py               # Pydantic schemas and request/response models
│   ├── main.py                 # FastAPI application routes and lifecycle
│   └── requirements.txt        # Backend Python dependencies
├── frontend/                   # Next.js web application
│   ├── src/
│   │   ├── app/                # Next.js routes and pages (customer, provider, auth, admin)
│   │   ├── components/         # Reusable UI components (chat, maps, provider cards)
│   │   └── lib/                # API helpers and utilities
│   ├── package.json            # Node.js dependencies and scripts
│   └── public/                 # Static assets
├── render.yaml                 # Render cloud deployment configuration
├── README.md                   # Project overview and setup instructions
└── Thesis_GM186Q.pdf           # Full Bachelor's Thesis document
```

---

## 🌐 Live Access & Demo Credentials

The platform is deployed and accessible online:

- **Live URL**: [https://www.bhavik-parmar.dev/](https://www.bhavik-parmar.dev/)

### Demo Accounts for Testing

| Role | Email | Password | What You Can Test |
| :--- | :--- | :--- | :--- |
| **Customer** | `test_customer@gmail.com` | `TestCustomer123!` | Create natural-language requests, interactive refinement, explore ranked provider recommendations with explanations, test booking workflows, submit reviews. |
| **Service Provider** | `test_provider@gmail.com` | `TestProvider123!` | Fresh account with pending setup: test AI extraction of capabilities from free-form text, set weekly availability, manage ongoing bookings. |

> **Note on LLM Service**: The platform uses free-tier LLM endpoints. In case of temporary delays or rate limits, retry the refinement or onboarding action.

---

## 💻 Local Setup & Installation

### Prerequisites

- **Python**: Version 3.10+ (Python 3.12 recommended)
- **Node.js**: Version 18+ or 20+
- **Supabase Account**: A Supabase project with PostgreSQL database configured
- **API Keys**: Google Gemini API key or Groq API key, and Geoapify API key (for maps/geocoding)

---

### 1. Backend Setup

1. Open a terminal and navigate to the `backend` directory:
   ```bash
   cd backend
   ```

2. Create and activate a Python virtual environment:
   ```bash
   # Windows (PowerShell)
   python -m venv venv
   .\venv\Scripts\Activate.ps1

   # Linux / macOS
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install required Python packages:
   ```bash
   pip install -r requirements.txt
   ```

4. Configure environment variables:
   Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
   Fill in your configuration values:
   ```ini
   SUPABASE_URL=https://your-project.supabase.co
   SUPABASE_KEY=your_supabase_service_or_anon_key
   DATABASE_URL=postgresql://postgres:password@db.your-project.supabase.co:5432/postgres
   GROQ_API_KEY=your_groq_api_key          # If using Groq
   GEMINI_API_KEY=your_gemini_api_key      # If using Gemini
   MODEL_IN_USE=gemini                     # Options: gemini or groq
   NEXT_PUBLIC_GEOAPIFY_API_KEY=your_geoapify_key
   ```

5. Start the backend development server:
   ```bash
   uvicorn main:app --reload --host 127.0.0.1 --port 8000
   ```
   The backend API will be running at `http://127.0.0.1:8000`. You can inspect interactive API documentation at `http://127.0.0.1:8000/docs`.

---

### 2. Frontend Setup

1. Open a new terminal and navigate to the `frontend` directory:
   ```bash
   cd frontend
   ```

2. Install dependencies:
   ```bash
   npm install
   ```

3. Configure environment variables:
   Copy `.env.example` to `.env.local` (or `.env`):
   ```bash
   cp .env.example .env.local
   ```
   Ensure the following variables are present:
   ```ini
   NEXT_PUBLIC_GEOAPIFY_API_KEY=your_geoapify_key
   NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
   ```

4. Start the frontend development server:
   ```bash
   npm run dev
   ```
   Open your browser and navigate to `http://localhost:3000`.

---

## 🔄 Core User Workflows

1. **Customer Request & Matching**:
   - Log in as a customer and submit a service request in natural language (e.g., *"I need an electrician to fix a broken kitchen socket this weekend in Budapest"*).
   - Answer interactive clarification questions presented by the AI assistant.
   - Review and confirm the structured brief.
   - Trigger the matching pipeline to view top-ranked providers with calculated suitability scores, evidence coverage, and clear explanations of why they were recommended.
2. **Booking & Reviews**:
   - Start a job directly from a provider's match card.
   - The provider marks the job complete once done; the customer confirms completion.
   - Submit a review, which is automatically analyzed into structured aspect sentiments to update future reputation calculations.
3. **Provider Experience Onboarding**:
   - Log in as a provider and enter professional background descriptions in free text.
   - The AI agent extracts relevant service categories, skills, and years of experience for confirmation before saving to the database.
   - Configure recurring weekly availability slots and radius of operation.

---

## 📄 License & Attribution

This project was developed for academic evaluation as a Bachelor's Thesis at the University of Dunaújváros. All rights reserved by the author.
