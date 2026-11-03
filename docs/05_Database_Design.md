# 5. Database Design

## 5.1 Database Overview

The system uses **PostgreSQL through Supabase** as its primary persistent data store.

The database is designed around four main areas:

1. **User and profile management**
2. **Service requests and structured request data**
3. **Provider matching data**
4. **Recommendation and service workflow data**

The database supports the recommendation algorithm by storing structured information rather than relying on raw natural-language data during matching.

The design uses a relational model for information that must be searched, filtered, joined, or ranked by the recommendation engine. Flexible or service-specific information may be stored using PostgreSQL `jsonb`.

---

## 5.2 Database ER Diagram

The following ER diagram represents the main database entities and their relationships.

```mermaid
erDiagram
    USER ||--o| CUSTOMER_PROFILE : has
    USER ||--o| PROVIDER_PROFILE : has

    CUSTOMER_PROFILE ||--o{ SERVICE_REQUEST : creates
    SERVICE_REQUEST ||--|| STRUCTURED_REQUEST : contains
    SERVICE_REQUEST ||--o{ REQUEST_SKILL : has
    SERVICE_REQUEST ||--o{ CUSTOMER_PRIORITY : defines
    SERVICE_REQUEST ||--o{ RECOMMENDATION : produces
    SERVICE_REQUEST ||--o{ QUOTATION : receives

    PROVIDER_PROFILE ||--|| PROVIDER_MATCHING_PROFILE : has
    PROVIDER_PROFILE ||--o{ PROVIDER_SERVICE : offers
    PROVIDER_PROFILE ||--o{ PROVIDER_SKILL : has
    PROVIDER_PROFILE ||--o{ PROVIDER_AVAILABILITY : defines
    PROVIDER_PROFILE ||--o{ PROVIDER_SERVICE_AREA : serves

    SERVICE_CATEGORY ||--o{ SERVICE_TYPE : contains
    SERVICE_TYPE ||--o{ SERVICE_SKILL : requires
    SKILL ||--o{ SERVICE_SKILL : relates_to
    SKILL ||--o{ SKILL_ALIAS : has

    SKILL ||--o{ PROVIDER_SKILL : assigned_to
    SERVICE_TYPE ||--o{ PROVIDER_SERVICE : offered_as

    SKILL ||--o{ REQUEST_SKILL : requested_as

    PROVIDER_PROFILE ||--o{ RECOMMENDATION : receives
    PROVIDER_PROFILE ||--o{ QUOTATION : submits

    SERVICE_REQUEST ||--o{ RECOMMENDATION : generates
    RECOMMENDATION ||--o{ RECOMMENDATION_FACTOR : contains
```

The diagram focuses on entities relevant to the MVP and recommendation process. Authentication internals are managed by Supabase Auth.

---

## 5.3 Core Entities

The main entities are:

```text
User
 ├── Customer Profile
 │      └── Service Requests
 │             ├── Structured Request
 │             ├── Request Skills
 │             ├── Customer Priorities
 │             ├── Recommendations
 │             └── Quotations
 │
 └── Provider Profile
        └── Provider Matching Profile
               ├── Services
               ├── Skills
               ├── Availability
               └── Service Areas

Matching Knowledge Base
 ├── Service Categories
 ├── Service Types
 ├── Skills
 ├── Skill Aliases
 └── Service-Skill Relationships
```

---

## 5.4 Table Specifications

### 5.4.1 `users`

Application-level user record linked to Supabase Auth.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | User identifier; references Supabase Auth user |
| `role` | `text` | `customer` or `provider` |
| `created_at` | `timestamptz` | Account creation time |
| `updated_at` | `timestamptz` | Last update time |

Authentication credentials are handled by Supabase Auth and are not stored in this table.

---

### 5.4.2 `customer_profiles`

Stores customer-specific information.

| Column | Type | Description |
|---|---|---|
| `user_id` | `uuid` PK/FK | References `users.id` |
| `name` | `text` | Customer name |
| `bio` | `text` | Short customer bio |
| `lat` | `double precision` | Optional profile latitude |
| `lon` | `double precision` | Optional profile longitude |
| `created_at` | `timestamptz` | Creation time |
| `updated_at` | `timestamptz` | Last update time |

---

### 5.4.3 `provider_profiles`

Stores provider-facing profile information.

| Column | Type | Description |
|---|---|---|
| `user_id` | `uuid` PK/FK | References `users.id` |
| `name` | `text` | Provider name |
| `description` | `text` | Provider description |
| `created_at` | `timestamptz` | Creation time |
| `updated_at` | `timestamptz` | Last update time |

Matching-specific data is kept in related tables rather than placing everything into this table.

---

### 5.4.4 `provider_matching_profiles`

Stores structured provider information used by the recommendation engine.

| Column | Type | Description |
|---|---|---|
| `provider_id` | `uuid` PK/FK | References `provider_profiles.user_id` |
| `delivery_types` | `text[]` | `remote`, `in_person`, or both |
| `experience_data` | `jsonb` | Structured experience information |
| `budget_data` | `jsonb` | Preferred/typical budget information |
| `rating` | `numeric` | Provider rating where available |
| `review_count` | `integer` | Number of reviews |
| `matching_data` | `jsonb` | Additional matching attributes |
| `updated_at` | `timestamptz` | Last update time |

---

## 5.5 Service and Skill Knowledge Base

The knowledge base is intentionally lightweight. It provides canonical terms and known aliases rather than attempting to represent all natural language.

### 5.5.1 `service_categories`

Stores high-level service categories.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Category identifier |
| `name` | `text` UNIQUE | Canonical category name |
| `description` | `text` | Optional description |
| `created_at` | `timestamptz` | Creation time |

Examples:

```text
Web Development
Home Repair
Tutoring
Cleaning
```

---

### 5.5.2 `service_types`

Stores specific service types.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Service type identifier |
| `category_id` | `uuid` FK | References `service_categories.id` |
| `name` | `text` UNIQUE | Canonical service type |
| `description` | `text` | Optional description |
| `created_at` | `timestamptz` | Creation time |

Example:

```text
Web Development
 ├── Frontend Development
 ├── Backend Development
 └── Full-Stack Development
```

---

### 5.5.3 `skills`

Stores canonical skills used for matching.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Skill identifier |
| `name` | `text` UNIQUE | Canonical skill name |
| `description` | `text` | Optional description |
| `created_at` | `timestamptz` | Creation time |

Examples:

```text
React
Python
Plumbing
Electrical Repair
```

---

### 5.5.4 `skill_aliases`

Stores known naming variations.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Alias identifier |
| `skill_id` | `uuid` FK | References `skills.id` |
| `alias` | `text` UNIQUE | Alternative name |
| `created_at` | `timestamptz` | Creation time |

Example:

```text
React
 ├── React.js
 ├── ReactJS
 └── React JS
```

The alias system is deliberately limited. Semantic interpretation remains the responsibility of the AI service.

---

### 5.5.5 `service_skills`

Defines relationships between service types and relevant skills.

| Column | Type | Description |
|---|---|---|
| `service_type_id` | `uuid` FK | References `service_types.id` |
| `skill_id` | `uuid` FK | References `skills.id` |
| `relationship_type` | `text` | Relationship classification |

Primary key:

```text
(service_type_id, skill_id)
```

Example:

```text
Frontend Development
 ├── React
 ├── JavaScript
 ├── TypeScript
 └── CSS
```

---

## 5.6 Provider Matching Data

### 5.6.1 `provider_services`

Associates providers with the services they offer.

| Column | Type | Description |
|---|---|---|
| `provider_id` | `uuid` FK | References `provider_profiles.user_id` |
| `service_type_id` | `uuid` FK | References `service_types.id` |
| `experience_level` | `text` | Provider experience for this service |
| `metadata` | `jsonb` | Optional service-specific information |

Primary key:

```text
(provider_id, service_type_id)
```

---

### 5.6.2 `provider_skills`

Associates providers with canonical skills.

| Column | Type | Description |
|---|---|---|
| `provider_id` | `uuid` FK | References `provider_profiles.user_id` |
| `skill_id` | `uuid` FK | References `skills.id` |
| `experience_level` | `text` | Optional skill experience level |
| `years_experience` | `numeric` | Optional years of experience |
| `metadata` | `jsonb` | Additional skill information |

Primary key:

```text
(provider_id, skill_id)
```

---

### 5.6.3 `provider_availability`

Stores provider availability relevant to matching.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Availability record |
| `provider_id` | `uuid` FK | References `provider_profiles.user_id` |
| `availability_data` | `jsonb` | Availability schedule/rules |
| `is_active` | `boolean` | Whether the record is active |

The exact scheduling model can remain flexible during MVP implementation.

---

### 5.6.4 `provider_service_areas`

Stores geographic service coverage.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Service-area identifier |
| `provider_id` | `uuid` FK | References `provider_profiles.user_id` |
| `area_data` | `jsonb` | Geographic area information |
| `is_active` | `boolean` | Whether the area is active |

The initial implementation can use structured location information without requiring a complex GIS implementation.

---

## 5.7 Service Requests

### 5.7.1 `service_requests`

Stores the customer's original request and its lifecycle.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Request identifier |
| `customer_id` | `uuid` FK | References `customer_profiles.user_id` |
| `raw_description` | `text` | Original natural-language request |
| `status` | `text` | Request lifecycle status |
| `created_at` | `timestamptz` | Creation time |
| `updated_at` | `timestamptz` | Last update time |

Example statuses:

```text
draft
refining
confirmed
matching
open
completed
cancelled
```

The original request is preserved to support evaluation of the AI refinement process.

---

## 5.8 Structured Request

### 5.8.1 `structured_requests`

Stores the confirmed structured representation generated with AI assistance.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Structured request identifier |
| `request_id` | `uuid` UNIQUE/FK | References `service_requests.id` |
| `service_category_id` | `uuid` FK | References `service_categories.id` |
| `service_type_id` | `uuid` FK | References `service_types.id` |
| `delivery_type` | `text` | Remote, in-person, or both |
| `location` | `jsonb` | Relevant service location |
| `experience_requirement` | `jsonb` | Experience requirement |
| `budget` | `jsonb` | Budget classification/range |
| `availability` | `jsonb` | Required/preferred timing |
| `other_requirements` | `jsonb` | Service-specific requirements |
| `ai_metadata` | `jsonb` | Optional AI processing metadata |
| `confirmed_at` | `timestamptz` | Customer confirmation time |

The structured request is the primary request input to the recommendation pipeline.

---

### 5.8.2 `request_skills`

Stores required and preferred skills associated with a request.

| Column | Type | Description |
|---|---|---|
| `request_id` | `uuid` FK | References `service_requests.id` |
| `skill_id` | `uuid` FK | References `skills.id` |
| `requirement_type` | `text` | `required` or `preferred` |
| `source` | `text` | AI-extracted, customer-selected, or manually added |

Primary key:

```text
(request_id, skill_id)
```

This distinction is important because required skills can participate in eligibility filtering, while preferred skills primarily affect suitability.

---

## 5.9 Customer Priorities

### 5.9.1 `customer_priorities`

Stores the customer's confirmed priorities for a request.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Priority record |
| `request_id` | `uuid` FK | References `service_requests.id` |
| `factor` | `text` | Predefined matching factor |
| `priority_level` | `numeric` | Relative importance |
| `metadata` | `jsonb` | Optional context |

Examples of factors:

```text
experience
budget
proximity
availability
reviews
preferred_skills
```

Customer priorities are used as input to context-aware weighting and cannot override mandatory eligibility requirements.

---

## 5.10 Recommendation Records

### 5.10.1 `recommendations`

Stores ranked provider recommendations for a request.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Recommendation identifier |
| `request_id` | `uuid` FK | References `service_requests.id` |
| `provider_id` | `uuid` FK | References `provider_profiles.user_id` |
| `score` | `numeric` | Final suitability score |
| `rank` | `integer` | Ranking position |
| `match_type` | `text` | Exact match or alternative |
| `explanation` | `text` | Human-readable explanation |
| `matching_data` | `jsonb` | Matching evidence |
| `created_at` | `timestamptz` | Recommendation creation time |

The recommendation record stores the result of the deterministic scoring and ranking process.

---

### 5.10.2 `recommendation_factors`

Stores factor-level results used to produce a recommendation score.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Factor record |
| `recommendation_id` | `uuid` FK | References `recommendations.id` |
| `factor` | `text` | Matching factor |
| `suitability_value` | `numeric` | Normalized value from 0 to 1 |
| `weight` | `numeric` | Applied factor weight |
| `weighted_value` | `numeric` | Suitability × weight |
| `evidence` | `jsonb` | Supporting matching information |

This table is useful for explainability and thesis evaluation because it preserves how a final score was produced.

---

## 5.11 Quotations

### 5.11.1 `quotations`

Stores provider quotations submitted for a service request.

| Column | Type | Description |
|---|---|---|
| `id` | `uuid` PK | Quotation identifier |
| `request_id` | `uuid` FK | References `service_requests.id` |
| `provider_id` | `uuid` FK | References `provider_profiles.user_id` |
| `price` | `numeric` | Quoted price |
| `description` | `text` | Quotation details |
| `status` | `text` | Quotation status |
| `created_at` | `timestamptz` | Creation time |
| `updated_at` | `timestamptz` | Last update time |

The customer can review quotations and make the final provider selection.

---

## 5.12 Selected Provider

The selected provider can initially be represented on the service request rather than requiring a separate entity.

Add the following fields to `service_requests`:

| Column | Type | Description |
|---|---|---|
| `selected_provider_id` | `uuid` FK | References `provider_profiles.user_id` |
| `selected_quotation_id` | `uuid` FK | References `quotations.id` |
| `selected_at` | `timestamptz` | Selection timestamp |

This keeps the MVP simple while preserving the final customer decision.

---

## 5.13 Main Relationships

```text
USER
 ├── CUSTOMER_PROFILE
 │       └── SERVICE_REQUEST
 │              ├── STRUCTURED_REQUEST
 │              ├── REQUEST_SKILL
 │              ├── CUSTOMER_PRIORITY
 │              ├── RECOMMENDATION
 │              │       └── RECOMMENDATION_FACTOR
 │              └── QUOTATION
 │
 └── PROVIDER_PROFILE
        ├── PROVIDER_MATCHING_PROFILE
        ├── PROVIDER_SERVICE
        ├── PROVIDER_SKILL
        ├── PROVIDER_AVAILABILITY
        └── PROVIDER_SERVICE_AREA


SERVICE_CATEGORY
 └── SERVICE_TYPE
        ├── SERVICE_SKILL ─── SKILL
        │                       └── SKILL_ALIAS
        │
        └── PROVIDER_SERVICE


SERVICE_REQUEST
 └── REQUEST_SKILL ─── SKILL
```

---

## 5.14 Recommendation Data Flow

The database participates in the recommendation process as follows:

```text
Structured Request
       │
       ├──────────────► Matching Knowledge Base
       │                       │
       │                       ▼
       │                Canonical terms
       │
       ▼
Provider Matching Data
       │
       ▼
Recommendation Engine
       │
       ▼
Recommendations
       │
       ├── Score
       ├── Rank
       ├── Factor Results
       ├── Matching Evidence
       └── Explanation
```

The recommendation engine reads structured request information and provider matching data, uses the knowledge base for canonicalization and matching support, and stores the resulting recommendations and factor-level evidence.

---

## 5.15 Indexing Considerations

Indexes should be added to fields frequently used during provider retrieval and request lookup.

Initial indexes should include:

```text
service_requests.customer_id
service_requests.status

structured_requests.service_category_id
structured_requests.service_type_id

request_skills.request_id
request_skills.skill_id

provider_services.provider_id
provider_services.service_type_id

provider_skills.provider_id
provider_skills.skill_id

provider_service_areas.provider_id

recommendations.request_id
recommendations.provider_id
recommendations.rank

quotations.request_id
quotations.provider_id

skill_aliases.alias
```

Composite indexes may be added after implementation profiling if provider retrieval requires them.

The project does not require premature database optimization.

---

## 5.16 JSONB Usage

`jsonb` is used selectively for information whose structure may vary between service types or evolve during implementation.

Suitable examples include:

- location data;
- availability rules;
- budget information;
- experience details;
- service-specific requirements;
- optional profile metadata;
- matching evidence;
- AI metadata.

Information that the recommendation engine frequently filters or joins should remain relational.

This provides a balance between a structured relational model and the flexibility required for different service categories.

---

## 5.17 Data Design Principles

The database follows these principles:

- **Structured matching data:** information used by the algorithm is represented in structured form.
- **Relational where necessary:** frequently queried matching attributes use relational tables.
- **Flexible where appropriate:** variable service-specific information may use `jsonb`.
- **Separation of concerns:** authentication, profiles, requests, matching data, and recommendation results have distinct responsibilities.
- **Traceability:** original requests and recommendation results are preserved for evaluation.
- **Controlled vocabulary:** only useful canonical terms and aliases are maintained.
- **Deterministic recommendation support:** the schema directly supports retrieval, eligibility, suitability, weighting, scoring, ranking, and explanation.
- **Minimality:** only data required for the MVP and thesis evaluation should be implemented.
- **Extensibility:** additional services, skills, and matching factors can be added without redesigning the entire system.

---

## 5.18 Implementation Scope

The following tables form the initial MVP database schema:

```text
users
customer_profiles
provider_profiles
provider_matching_profiles

service_categories
service_types
skills
skill_aliases
service_skills

provider_services
provider_skills
provider_availability
provider_service_areas

service_requests
structured_requests
request_skills
customer_priorities

recommendations
recommendation_factors
quotations
```

The schema should be implemented in Supabase using PostgreSQL migrations.

Additional tables should only be introduced when a concrete MVP feature requires them.

The database design is intentionally detailed enough to begin implementation while leaving low-level constraints and service-specific fields open for implementation refinement.
