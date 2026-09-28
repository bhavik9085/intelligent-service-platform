# 4. System Architecture

## 4.1 Architecture Overview

The system follows a modular client–server architecture consisting of a web frontend, backend API, AI-assisted request processing, a recommendation engine, a lightweight matching knowledge base, and a PostgreSQL database.

The architecture separates natural-language understanding from deterministic provider matching and ranking. The AI is responsible for interpreting and structuring customer requests and generating context-aware weighting information. The recommendation engine then performs provider retrieval, eligibility evaluation, suitability calculation, scoring, and ranking using the structured data.

```text
┌──────────────────────────────┐
│          Frontend            │
│     Next.js + TypeScript     │
│                              │
│ Customer / Provider UI       │
└──────────────┬───────────────┘
               │ REST / JSON
               ▼
┌──────────────────────────────┐
│        Backend API           │
│       FastAPI / Python       │
│                              │
│ Authentication & Profiles    │
│ Service Requests             │
│ AI Coordination              │
│ Recommendations              │
│ Notifications / Quotations   │
└───────┬──────────┬───────────┘
        │          │
        ▼          ▼
┌──────────────┐  ┌────────────────────────┐
│ AI Service   │  │ Recommendation Engine  │
│              │  │                        │
│ Request      │  │ Retrieval              │
│ understanding│  │ Eligibility            │
│ & refinement │  │ Suitability            │
│              │  │ Weighting              │
│ Context-aware│  │ Scoring                │
│ weighting    │  │ Ranking                │
└──────────────┘  │ Explanation            │
                  └───────────┬────────────┘
                              │
                 ┌────────────┴─────────────┐
                 │ Matching Knowledge Base  │
                 │                          │
                 │ Canonical services       │
                 │ Canonical skills         │
                 │ Known aliases            │
                 │ Basic relationships      │
                 └────────────┬─────────────┘
                              │
                              ▼
                    ┌────────────────────┐
                    │ PostgreSQL /       │
                    │ Supabase           │
                    └────────────────────┘
```

## 4.2 System Components

### Frontend

The frontend provides the user interface for customers and service providers.

Main responsibilities:

* user registration and authentication interface;
* customer and provider profile management;
* natural-language service request creation;
* displaying AI-refined request information;
* collecting customer priorities and confirmation;
* displaying provider recommendations and explanations;
* provider opportunity and quotation interface;
* customer provider selection.

**Technology:** Next.js, TypeScript.

### Backend API

The backend acts as the central application layer and coordinates communication between the frontend, AI service, recommendation engine, knowledge base, and database.

Main responsibilities:

* API endpoints;
* authentication and authorization;
* user and profile management;
* service request management;
* coordination of AI processing;
* invocation of the recommendation engine;
* recommendation and quotation management;
* notification handling;
* persistence and retrieval of application data.

**Technology:** FastAPI, Python.

### AI Service

The AI service handles tasks that require natural-language understanding.

It has two defined responsibilities:

1. **Request understanding and refinement**

   * interpret the customer's natural-language description;
   * identify missing or ambiguous information;
   * assist in refining the request;
   * produce the structured request representation.

2. **Context-aware weighting**

   * interpret the confirmed request and customer priorities;
   * determine appropriate weights for predefined matching factors.

The AI does **not** directly select or rank providers. Its output is passed to the deterministic recommendation engine.

### Matching Knowledge Base

The matching knowledge base provides a controlled vocabulary used by the recommendation process.

It contains only the information needed to normalize and support matching, such as:

* canonical service categories and types;
* canonical skills;
* known aliases and common naming variations;
* basic service–skill relationships where required.

For example:

```text
React
├── React.js
├── ReactJS
└── React JS
```

These terms can be normalized to the same canonical skill, `React`.

The knowledge base is **not intended to represent natural language comprehensively**. Semantic interpretation remains the responsibility of the AI service.

### Recommendation Engine

The recommendation engine implements the provider matching algorithm defined in the project.

Its processing stages are:

```text
Structured Request
        ↓
Candidate Retrieval
        ↓
Eligibility Evaluation
        ↓
Suitability Evaluation
        ↓
Context-Aware Weighting
        ↓
Score Calculation
        ↓
Final Ranking
        ↓
Recommendation Explanation
```

The engine is implemented as independent modules so that each stage can be tested separately.

A possible implementation structure is:

```text
recommendation/
├── pipeline.py
├── retrieval.py
├── eligibility.py
├── suitability.py
├── weighting.py
├── scoring.py
├── ranking.py
└── explanation.py
```

`pipeline.py` coordinates the stages while the individual modules contain the corresponding matching logic.

The detailed algorithm remains defined in the separate algorithm design document.

### Database

The system uses PostgreSQL, accessed through Supabase.

The database stores:

* user accounts and profiles;
* customer and provider information;
* provider matching information;
* service requests;
* structured request data;
* service and skill knowledge;
* recommendations and scores;
* quotations and related workflow data.

The detailed relational/data model is defined separately in `05_Database_Design.md`.

## 4.3 Main Data Flow

The primary system workflow is:

```text
Customer
   ↓
Natural-language request
   ↓
AI request understanding & refinement
   ↓
Structured request
   ↓
Canonical term normalization
   ↓
Customer confirmation + priorities
   ↓
Recommendation Engine
   ↓
Candidate retrieval
   ↓
Eligibility filtering
   ↓
Suitability evaluation
   ↓
Context-aware weighting
   ↓
Scoring and ranking
   ↓
Recommendations + explanations
   ↓
Provider notifications / opportunities
   ↓
Quotations
   ↓
Customer selects provider
```

The customer remains responsible for the final provider selection. The system provides decision support rather than making an autonomous selection.

## 4.4 Architectural Boundaries

The architecture separates the following responsibilities:

| Component             | Responsibility                                             |
| --------------------- | ---------------------------------------------------------- |
| Frontend              | User interaction and presentation                          |
| Backend API           | Application coordination and business operations           |
| AI Service            | Natural-language understanding and context-aware weighting |
| Knowledge Base        | Controlled vocabulary and term normalization               |
| Recommendation Engine | Deterministic matching, scoring and ranking                |
| Database              | Persistent application and matching data                   |

The AI must not bypass the recommendation engine to directly determine the final provider ranking.

Mandatory eligibility requirements are evaluated independently of customer priorities and AI-generated weights. Therefore, context-aware weighting cannot make an ineligible provider eligible.

## 4.5 Technology Stack

| Layer                 | Technology                  |
| --------------------- | --------------------------- |
| Frontend              | Next.js + TypeScript        |
| Backend               | FastAPI + Python            |
| Database              | PostgreSQL / Supabase       |
| Authentication        | Supabase Auth               |
| AI                    | Local/API-based LLM service |
| Recommendation Engine | Python                      |
| Knowledge Base        | PostgreSQL data             |
| API Communication     | REST / JSON                 |
| Development           | Git + GitHub                |

The exact AI model and deployment configuration may be finalized during implementation based on practical testing and available resources.

## 4.6 Deployment Concept

During development, the frontend, backend, database, and AI service may run as separate local services.

```text
Browser
   │
   ▼
Frontend
   │
   ▼
Backend API
   ├── AI Service
   ├── Recommendation Engine
   ├── Matching Knowledge Base
   │
   └── Supabase PostgreSQL
```

The architecture keeps the major components sufficiently separated so that individual components can be modified or replaced without changing the core recommendation logic.

## 4.7 Architectural Principles

The implementation follows these principles:

* **Separation of concerns:** UI, application logic, AI processing, recommendation logic, and persistence are separated.
* **Semantic AI, deterministic matching:** AI handles natural-language interpretation, while matching and ranking use explicit algorithmic logic.
* **Lightweight knowledge base:** only required canonical terms, aliases, and relationships are maintained.
* **Controlled AI usage:** AI is used where natural-language understanding or contextual interpretation is required.
* **Explainability:** recommendations are generated together with reasons derived from actual matching results.
* **Modularity:** recommendation stages can be tested independently.
* **Extensibility:** additional services, matching factors, and provider attributes can be added without redesigning the complete system.
* **Human decision authority:** the system recommends suitable providers, while the customer makes the final selection.
