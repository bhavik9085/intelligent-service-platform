# Intelligent Service Request and Provider Recommendation Platform

## Product Requirements Document (PRD)

**Version:** 1.0


**Status:** 


**Author:** Bhavik Parmar



---

# 1. Algorithm Scope and Boundaries

## 1.1 Purpose

The Provider Matching and Recommendation System is responsible for identifying, evaluating, and ranking service providers based on how well they match a customer's confirmed service request.

The system follows a multi-stage recommendation pipeline rather than relying on a single scoring formula.

Its main responsibilities are to:

- retrieve potentially relevant providers;
- determine which providers are eligible for the request;
- evaluate the suitability of eligible providers;
- apply context-aware weighting;
- calculate final scores and rank providers;
- generate clear reasons for recommendations.

The system recommends providers but does not make the final hiring decision.

---

## 1.2 Position Within the Overall System

The recommendation pipeline operates after the customer's service request has been understood and structured.

```text
Customer Service Description
        ↓
AI-Assisted Request Understanding and Refinement
        ↓
Structured Service Request
        ↓
Customer Confirmation
        ↓
Provider Matching and Recommendation Pipeline
        ↓
Ranked Provider Recommendations
        ↓
Customer Reviews Providers and Quotations
        ↓
Customer Makes Final Selection
```

The pipeline receives a structured and confirmed request rather than directly processing the customer's original natural-language description.

## 1.3 AI Responsibilities

At this stage, AI has two responsibilities.

1. Request Understanding and Refinement

AI converts the customer's natural-language request into structured information that can be used by the recommendation pipeline.

This includes:

- understanding the service request;
- extracting relevant requirements;
- identifying missing or ambiguous information;
- asking clarification questions where necessary;
- producing a structured request for customer confirmation.

AI does not select or rank providers during this stage.

2. Context-Aware Weighting

AI analyses the context of the confirmed request to determine which suitability factors should be more or less important for that specific request.

For example, different requests may place different importance on factors such as experience, location, availability, budget compatibility, or other suitability factors.

AI provides context-aware weighting information to the recommendation pipeline, but it does not directly calculate provider scores or determine the final ranking.

```text
Structured Request
        ↓
AI Context Analysis
        ↓
Context-Aware Weighting Information
        ↓
Deterministic Provider Evaluation
        ↓
Final Ranking
```

The exact context-aware weighting model will be defined later.

## 1.4 Provider Matching and Recommendation Pipeline

The pipeline is responsible for the actual provider evaluation and ranking process.

```text
Structured and Confirmed Request
        ↓
1. Candidate Retrieval
        ↓
2. Eligibility Evaluation
        ↓
3. Suitability Evaluation
        ↓
4. Context-Aware Weight Application
        ↓
5. Score Aggregation
        ↓
6. Final Ranking
        ↓
7. Recommendation Explanation
        ↓
Ranked Provider Recommendations
```

#### 1. Candidate Retrieval

Identifies providers who are potentially relevant to the request.

#### 2. Eligibility Evaluation

Determines whether a provider satisfies the mandatory requirements of the request.

#### 3. Suitability Evaluation

Evaluates how well each eligible provider matches the specific request.

#### 4. Context-Aware Weight Application

Applies the importance of each suitability factor based on the request context and customer priorities.

#### 5. Score Aggregation

Combines the evaluated suitability factors into a final provider score.

#### 6. Final Ranking

Orders eligible providers according to their final scores and applies tie-resolution rules where necessary.

#### 7. Recommendation Explanation

Generates clear reasons based on the factors that contributed to each provider's recommendation.

The detailed logic for each stage will be defined in later sections.

1.5 Responsibilities Outside the Pipeline

The following are outside the scope of the provider matching and recommendation pipeline:

- conducting the customer conversation;
- asking clarification questions;
- modifying the customer's confirmed request;
- managing provider profiles and provider information;
- managing provider availability;
- sending notifications;
- comparing quotations;
- selecting the final provider;
- managing payments, contracts, disputes, or service execution.

These functions may interact with the recommendation system but are not part of its matching and ranking logic.

## 1.6 Core Boundary

The responsibility boundary is defined as follows:
```text
AI
├── Understands and refines the customer request
└── Analyses request context for context-aware weighting

        ↓

Provider Matching and Recommendation Pipeline
├── Retrieves candidates
├── Evaluates eligibility
├── Evaluates suitability
├── Applies context-aware weighting
├── Calculates scores
├── Ranks providers
└── Generates recommendation reasons

        ↓

Customer
└── Makes the final provider selection
```
AI may influence how suitability factors are weighted for a specific request, but the actual provider evaluation, score calculation, and final ranking are handled by the deterministic recommendation pipeline.

## 1.7 Core Design Principles

The system should follow these principles:

- Multi-stage: Retrieval, eligibility, suitability, scoring, and ranking are treated as separate stages.
- Deterministic where practical: Given the same inputs and weighting information, the pipeline should produce the same result.
- Context-aware: The importance of suitability factors may vary depending on the request.
- Explainable: Recommendations should be supported by identifiable matching reasons.
- Eligibility before suitability: Providers must satisfy mandatory requirements before being comparatively ranked.
- Priorities cannot override mandatory requirements: Customer preferences can influence ranking but cannot make an ineligible provider eligible.
- Fair handling of missing optional information: Missing optional information should not automatically result in unfair exclusion.
- Recommendation, not autonomous selection: The customer remains responsible for the final provider decision.

## 1.8 Future AI Use

Future versions may use AI to analyse provider reviews and derive structured contextual information or keywords from review content. This information may later be incorporated into provider matching.

This capability is outside the scope of the current algorithm design. At this stage, AI is limited to request understanding and refinement, and context-aware weighting.

# 2. Algorithm Input Data Model

The Provider Matching and Recommendation Pipeline uses three main sources of input:

1. Structured Request Profile
2. Provider Matching Profile
3. Matching Knowledge Base

These represent logical matching inputs and do not define the platform's database schema or complete customer and provider profiles.

```text
Structured Request Profile
        +
Context-Aware Weighting Information
        +
Provider Matching Profiles
        +
Matching Knowledge Base
        ↓
Provider Matching and Recommendation Pipeline
````

## 2.1 Structured Request Profile

The Structured Request Profile describes what the customer needs. It is produced through the AI-assisted request understanding and refinement process and confirmed by the customer before entering the recommendation pipeline.

The profile may contain:

* **Service category** — the broad category of service requested.
* **Service type** — the specific type of service required within the category.
* **Delivery type** — how the service is expected to be delivered, such as in-person, remote, or another supported delivery method.
* **Service location** — the location where the service is required when location is relevant.
* **Required skills or requirements** — mandatory skills, capabilities, or other requirements needed to fulfil the request.
* **Preferred skills or requirements** — non-mandatory preferences that may improve provider suitability.
* **Experience requirements** — required or preferred experience relevant to the request.
* **Budget classification** — the customer's budget information in the format used by the matching system.
* **Availability or time requirements** — when the service is needed or any relevant timing constraints.
* **Customer priorities** — factors the customer considers more important when comparing suitable providers.
* **Other service-specific requirements** — additional requirements relevant to the specific service that do not fit the general fields above.

Not every field will necessarily be relevant to every service request. The required fields and interpretation of service-specific requirements may depend on the service category and type.

The profile may also include **context-aware weighting information** derived by AI from the confirmed request. This information is used later to determine the relative importance of suitability factors.

---

## 2.2 Provider Matching Profile

The Provider Matching Profile contains the provider information relevant to evaluating whether the provider can fulfil a request and how suitable the provider is compared with other eligible providers.

The profile may contain:

* **Offered services** — service categories and service types offered by the provider.
* **Skills** — the provider's relevant skills and capabilities.
* **Experience entries** — structured information about the provider's individual experience and its relevance.
* **Delivery capabilities** — the delivery methods supported by the provider.
* **Service location or service area** — locations or geographical areas the provider can serve.
* **Availability** — the provider's current or relevant availability information.
* **Preferred budget levels** — the budget levels or classifications preferred by the provider.
* **Reviews and ratings** — provider review and rating information used by the matching system.
* **Other provider-specific matching information** — additional information relevant to a specific service or matching requirement.

The Provider Matching Profile contains only information relevant to the recommendation process. It does not represent the provider's complete platform profile.

---

## 2.3 Matching Knowledge Base

The Matching Knowledge Base provides the structured relationships needed to interpret and compare information between the Structured Request Profile and Provider Matching Profiles.

It may contain:

* **Service categories** — the supported high-level service categories.
* **Service types** — the specific services within each category.
* **Canonical skills** — the standardised representation of skills used by the matching system.
* **Skill aliases and synonyms** — alternative terms that refer to the same or closely related skills.
* **Relationships between skills** — information describing how skills are related to each other.
* **Relationships between services and skills** — information describing which skills are relevant to particular service categories or service types.

The Matching Knowledge Base helps the system interpret equivalent or related information consistently instead of relying only on exact text matches.

---

## 2.4 Input Boundary

The recommendation pipeline operates on matching-relevant information rather than raw platform data.

```text
Customer Request
        ↓
AI-Assisted Understanding and Structuring
        ↓
Structured Request Profile
        ↓
Customer Confirmation

Provider Profile
        ↓
Matching-Relevant Information
        ↓
Provider Matching Profile

Service and Skill Information
        ↓
Structured Relationships
        ↓
Matching Knowledge Base

All Inputs
        ↓
Provider Matching and Recommendation Pipeline
```

The exact structure, data types, validation rules, and technical storage of these inputs will be defined during later stages of the system design. This section only defines the logical information required by the matching and recommendation process.

The next logical section is **Section 3: Hard Requirements vs Suitability Factors**. This is where we take every field from these input profiles and decide whether it is used for **candidate retrieval, eligibility, suitability scoring, weighting, or only context interpretation**. That is the point where the actual algorithm design starts becoming concrete.

# 3. Hard Requirements vs Suitability Factors

## 3.1 Purpose

The recommendation system separates provider evaluation into two main concepts:

- **Eligibility** — determines whether a provider can reasonably fulfil the request.
- **Suitability** — determines how well an eligible provider matches the specific request.

This prevents providers from compensating for a failure of a mandatory requirement through strong performance in unrelated factors.

---

## 3.2 Classification Framework

Each relevant request or provider factor is assigned a role within the recommendation pipeline.

| Role | Purpose |
|---|---|
| Candidate Retrieval | Identifies providers that may be relevant to the request. |
| Eligibility | Filters providers that cannot fulfil mandatory requirements. |
| Suitability | Compares how well eligible providers fit the request. |
| Context-Aware Weighting | Determines the relative importance of suitability factors for the specific request. |

A factor may participate in more than one stage where appropriate.

---

## 3.3 Factor Classification

| Factor | Primary Role | Rule |
|---|---|---|
| Service category/type | Retrieval + Eligibility | Provider must offer the requested service or a valid compatible service. |
| Delivery type | Retrieval + Eligibility | Required delivery method must be supported when mandatory. |
| Service location | Retrieval + Eligibility | Physical-service requests require location compatibility. |
| Required skills/requirements | Retrieval + Eligibility | Mandatory requirements must be sufficiently matched. |
| Preferred skills/requirements | Suitability | Preferred requirements improve provider suitability but do not determine eligibility. |
| Experience requirements | Eligibility or Suitability | Mandatory experience requirements affect eligibility; otherwise experience contributes to suitability. |
| Budget compatibility | Suitability | Budget mismatch affects suitability but does not automatically exclude a provider. |
| Availability/time requirements | Eligibility or Suitability | Mandatory timing constraints affect eligibility; softer timing preferences affect suitability. |
| Customer priorities | Context-Aware Weighting | Priorities influence the relative importance of suitability factors. |
| Reviews and ratings | Suitability | Review and rating information contributes to provider suitability. |
| Other service-specific requirements | Eligibility or Suitability | Classification depends on whether the requirement is mandatory or preferred. |
| Knowledge Base relationships | Matching Support | Used to interpret and compare services, skills, aliases, synonyms, and related concepts. |

---

## 3.4 Eligibility Rules

A provider is eligible when all applicable mandatory requirements are satisfied.

The following rules apply:

### Experience

Experience is treated as an eligibility requirement only when the customer specifies a mandatory experience requirement.

Otherwise, relevant experience contributes to the provider's suitability score.

### Location

For services requiring physical presence, location or service-area compatibility is an eligibility requirement.

For remote services, location is not an eligibility requirement unless the request specifies another location-related constraint.

### Availability

Availability is an eligibility requirement when the customer specifies a mandatory time constraint.

If timing is expressed as a preference rather than a requirement, it contributes to suitability instead.

### Required Skills

Required skills are treated as eligibility requirements when they are mandatory.

A required skill does not necessarily require an exact text match. Canonical skills, aliases, synonyms, and defined skill relationships from the Matching Knowledge Base may be used to determine whether the provider sufficiently satisfies the requirement.

---

## 3.5 Suitability Factors

Once eligibility has been established, providers are compared using suitability factors.

Potential suitability factors include:

- preferred skills and requirements;
- relevant experience;
- budget compatibility;
- reviews and ratings;
- timing preferences;
- other non-mandatory service requirements.

The importance of these factors may vary between requests through the context-aware weighting mechanism.

The exact scoring method and weight values will be defined in later sections.

---

## 3.6 Budget Treatment

Budget is treated as a suitability factor rather than a default eligibility requirement.

A provider whose preferred budget level does not closely match the customer's budget may receive a lower suitability score, but should not automatically be excluded.

This is particularly important because the initial recommendation occurs before providers submit quotations. Budget compatibility at this stage is therefore an indicator of likely fit rather than a definitive price constraint.

---

## 3.7 Customer Priorities

Customer priorities do not directly determine eligibility.

Instead, they influence the relative importance of suitability factors.

For example:

```text
Customer prioritises:
Speed > Experience > Budget

        ↓

Context-Aware Weighting

        ↓

Suitability factors are weighted accordingly
```

Customer priorities cannot override mandatory eligibility requirements.

## 3.8 Overall Rule

The core evaluation principle is:

```text
Candidate Retrieval
        ↓
Mandatory Eligibility
        ↓
Eligible Providers Only
        ↓
Suitability Evaluation
        ↓
Context-Aware Weighting
        ↓
Final Score
        ↓
Ranking
```

A provider that fails a mandatory requirement is excluded from normal suitability ranking, while eligible providers are compared according to how well they fit the customer's specific request.

This gives us the classification layer without prematurely deciding **how much** each suitability factor contributes. The next section can therefore move into **Candidate Retrieval**, where we define how the system efficiently gets from the full provider pool to the candidates that are actually worth evaluating.


# 4. Candidate Retrieval

## 4.1 Purpose

Candidate Retrieval identifies providers who are potentially relevant to a service request before detailed eligibility and suitability evaluation.

The purpose of this stage is to reduce the provider pool while retaining providers who may reasonably match the request.

Candidate retrieval does not determine the final provider ranking.

---

## 4.2 Retrieval Inputs

Candidate retrieval primarily uses:

- service category and type;
- required skills and requirements;
- delivery type;
- service location and service area;
- provider availability;
- relevant service-specific requirements.

The Matching Knowledge Base is used to interpret relationships between services, skills, aliases, synonyms, and related concepts.

---

## 4.3 Retrieval Process

The retrieval process follows these stages:

```text
All Available Providers
        ↓
Service Compatibility
        ↓
Delivery Compatibility
        ↓
Skill and Requirement Matching
        ↓
Location / Service Area Matching
        ↓
Availability Check
        ↓
Candidate Provider Pool
        ↓
Eligibility Evaluation
```

Retrieval should be sufficiently broad to avoid excluding potentially suitable providers before the more detailed evaluation stages.

## 4.4 Service Matching

Providers are first considered based on the services they offer.

The system should support both:

- direct service matches; and
- valid related or compatible service matches defined in the Matching Knowledge Base.

The Knowledge Base should therefore allow relationships between service categories, service types, and related services.

Exact service matching should receive higher relevance than broader related-service matching where both are available.

## 4.5 Skill Matching

Required skills are matched using the Matching Knowledge Base rather than relying only on exact text comparison.

The system should recognise:

- exact matches;
- canonical equivalents;
- aliases and synonyms;
- defined related skills;
- broader or narrower skill relationships where applicable.

For example:
```text
Customer Requirement
        ↓
"React.js"
        ↓
Canonical Skill: React
        ↓
Provider:
"React"
"React.js"
"Frontend Development"
        ↓
Matching Relationship
```

The exact strength assigned to different skill relationships will be defined during the suitability evaluation stage.

## 4.6 Delivery and Location Matching

The retrieval stage considers whether the provider can deliver the requested service in the required way.

For Remote services:

- physical location is not used as a geographic restriction;
- the provider must support remote delivery.

For In-Person services:

- the provider must support in-person delivery;
- the provider's service area is compared with the request location.

For providers supporting Both, the applicable delivery method determines which matching rules are used.

## 4.7 Availability

Only providers who are currently available for a new service opportunity should normally enter the candidate pool.

Providers who are currently unavailable because they are already handling an active service are excluded from new candidate retrieval.

## 4.8 Retrieval vs Eligibility

Candidate retrieval and eligibility are related but separate stages.

Retrieval identifies providers who appear potentially relevant, while eligibility determines whether they satisfy all mandatory requirements.

Therefore, retrieval should not apply overly strict suitability rules.

```text
Candidate Retrieval
    ↓
Potentially Relevant Providers
    ↓
Eligibility Filtering
    ↓
Eligible Providers
    ↓
Suitability Evaluation
```

## 4.9 Insufficient Candidates

If the initial retrieval produces too few candidates, the system may broaden retrieval using valid relationships from the Matching Knowledge Base.

The preferred order is:

```text
Direct Matches
      ↓
Equivalent Matches
      ↓
Related Matches
      ↓
Broader Compatible Matches
```

Broader retrieval should not automatically make a provider eligible. Retrieved providers must still pass the normal eligibility evaluation.

If no providers satisfy the mandatory requirements after eligibility evaluation, the fallback behaviour defined in the PRD applies: the system presents suitable alternatives separately from exact matches.

## 4.10 Retrieval Output

The output of Candidate Retrieval is a pool of potentially relevant providers containing the information required for the next stage.

```text
Structured Request
        +
Provider Matching Profiles
        +
Matching Knowledge Base
        ↓
Candidate Retrieval
        ↓
Candidate Provider Pool
        ↓
Eligibility Evaluation
```

The retrieval stage does not calculate the final suitability score or determine the final provider ranking.

## 5. Eligibility Evaluation

### 5.1 Purpose

Eligibility evaluation is the **hard-filtering stage** of the matching pipeline. Its purpose is to determine whether a candidate provider satisfies all **mandatory requirements** of the structured request.

Only eligible providers proceed to suitability evaluation and final ranking.

### 5.2 Eligibility Rules

Each candidate provider is evaluated against the mandatory requirements:

| Requirement | Eligibility Rule |
|---|---|
| **Service category/type** | Provider must offer the requested service or a compatible service defined in the Matching Knowledge Base. |
| **Delivery type** | Provider must support the required delivery method (Remote, In-Person, or Both). |
| **Location / service area** | For in-person services, the provider must serve the requested location or fall within the defined service area. Remote services do not require geographic compatibility unless explicitly specified. |
| **Required skills** | Provider must satisfy mandatory skills/requirements using exact matches, canonical equivalents, aliases/synonyms, or valid Knowledge Base relationships. |
| **Experience requirement** | Applied as an eligibility condition only when the customer explicitly marks the experience requirement as mandatory. |
| **Availability** | Provider must be currently available when the request contains a mandatory availability/time constraint. |
| **Mandatory timing requirements** | Provider must be able to satisfy explicitly mandatory timing or deadline requirements. |
| **Other mandatory requirements** | Any service-specific requirement explicitly defined as mandatory must be satisfied. |

### 5.3 Eligibility Decision

Eligibility is evaluated as a binary condition:

```text
Provider satisfies all mandatory requirements
        ↓
     Eligible
        ↓
Suitability Evaluation

If a provider fails any mandatory requirement, the provider is excluded from the exact-match recommendation pool.

Optional requirements, missing optional information, budget mismatch, and customer priorities do not make a provider ineligible. These factors are handled during suitability evaluation.

5.4 Knowledge Base Usage

The Matching Knowledge Base is used when evaluating service and skill compatibility. Therefore, eligibility does not depend solely on exact text matching.

For example:

```text
Required skill:
"React.js"

Provider skill:
"React"

Knowledge Base:
React → React.js
```

The provider may therefore satisfy the requirement through a defined canonical or equivalent relationship.

## 5.5 No-Eligible-Provider Handling

If no providers satisfy all mandatory requirements:

```text
Candidate Providers
        ↓
Eligibility Evaluation
        ↓
No Eligible Providers
        ↓
Fallback / Alternative Matching
```

The system must not silently treat ineligible providers as exact matches.

Alternative providers may be identified by relaxing retrieval breadth, using broader Knowledge Base relationships, and presented separately from exact matches as defined in the PRD.

## 5.6 Output

The eligibility stage produces:

- Eligible Provider Pool — providers that satisfy all mandatory requirements.
- Excluded Providers — providers that failed one or more mandatory requirements, together with the failed requirement(s) for internal traceability.

Only the Eligible Provider Pool is passed to the suitability evaluation stage.


## 6. Suitability Evaluation

### 6.1 Purpose

Suitability evaluation determines **how well each eligible provider fits the customer's request**.

Unlike eligibility evaluation, which uses mandatory yes/no conditions, suitability evaluation considers the degree of compatibility across multiple factors.

Only providers that pass the eligibility stage are evaluated.

### 6.2 Suitability Factors

The following factors contribute to provider suitability:

| Factor | Evaluation |
|---|---|
| **Required skills/requirements** | Measures the strength and completeness of the provider's match with the requested skills and requirements. |
| **Preferred skills/requirements** | Measures how many preferred skills or requirements the provider satisfies. |
| **Experience** | Evaluates the provider's relevant experience, including years of experience and similarity to the requested experience requirements. |
| **Service compatibility** | Evaluates how closely the provider's offered service matches the requested service, including relevant relationships from the Knowledge Base. |
| **Delivery compatibility** | Evaluates how well the provider's supported delivery method matches the customer's preferred method. |
| **Location/service area** | For applicable in-person services, evaluates the quality of the geographic match beyond the basic eligibility requirement. |
| **Budget compatibility** | Evaluates compatibility between the customer's contextual budget level and the provider's preferred budget level. |
| **Availability/time fit** | Evaluates how well the provider's availability matches the requested timing when timing is not a mandatory eligibility condition. |
| **Reviews and ratings** | Considers the provider's platform review and rating information as an indication of previous customer experience. |
| **Customer priorities** | Influences the relative importance of the suitability factors through context-aware weighting. |

### 6.3 Factor Evaluation

Each suitability factor is converted into a normalized value that represents the provider's degree of compatibility with that factor.

The evaluation should use the available structured provider information and the Matching Knowledge Base rather than relying only on exact text matching.

For example, skill compatibility may consider:

    Exact match
    → Canonical equivalent
    → Alias / synonym
    → Related skill
    → Broader compatible skill

The exact evaluation method may differ between factors, but each factor must produce a value that can be combined during score aggregation.

### 6.4 Budget Compatibility

Budget is treated as a **suitability factor rather than a default eligibility requirement**.

A mismatch between the customer's contextual budget level and the provider's preferred budget level reduces suitability but does not automatically exclude the provider.

For example:

    Customer Budget Level: Mid
    Provider Budget Level: High

The provider may remain eligible but receive a lower suitability contribution for budget compatibility.

### 6.5 Missing Information

Missing optional provider or request information does not automatically result in a zero suitability score or provider exclusion.

When a factor cannot be evaluated reliably, the system should avoid treating the missing information as evidence of poor suitability.

The handling of missing values is therefore separated from the eligibility decision and score aggregation logic.

### 6.6 Output

The suitability evaluation stage produces a set of **factor-level suitability values** for each eligible provider.

These values are then passed to the **Context-Aware Weighting and Score Aggregation** stages to calculate the provider's final suitability score.

## 7. Context-Aware Weighting

### 7.1 Purpose

Context-aware weighting determines the **relative importance of suitability factors for a specific service request**.

The purpose is to ensure that the final recommendation reflects the customer's requirements and priorities rather than applying the same fixed factor weights to every request.

### 7.2 Input

The weighting process uses:

- Structured Request Profile
- Customer priorities
- Request-specific requirements and context
- Suitability factors
- AI-generated context-aware weighting information

The AI analyzes the confirmed request context and determines how the predefined suitability factors should be prioritized.

### 7.3 Predefined Suitability Factors

The system maintains a predefined set of suitability factors, including:

- Required skills and requirements
- Preferred skills and requirements
- Experience
- Service compatibility
- Delivery compatibility
- Location/service area
- Budget compatibility
- Availability/time fit
- Reviews and ratings

The AI does not create arbitrary new scoring factors. It adjusts the relative importance of the predefined factors based on the request context.

### 7.4 AI Weighting Process

The weighting process follows:

    Confirmed Structured Request
                ↓
       Request Context Analysis
                ↓
       Customer Priority Analysis
                ↓
    Weight Assignment / Adjustment
                ↓
      Context-Aware Factor Weights

The AI may increase or decrease the importance of individual suitability factors depending on the specific request.

For example, if a customer identifies experience as a high priority, the experience factor may receive a higher weight than it would for a request where experience is less important.

### 7.5 Weight Constraints

The weighting process must follow these rules:

- Mandatory eligibility requirements cannot be overridden by weighting.
- Customer priorities may influence suitability weights but cannot make an ineligible provider eligible.
- Weights must remain within predefined system boundaries.
- The same suitability factors must remain available for comparison across providers.
- AI-generated weights must be converted into a structured format before being used by the scoring system.
- Final provider scores must be calculated by deterministic scoring logic rather than directly generated by the AI.

### 7.6 Separation of AI and Deterministic Scoring

AI is responsible for **interpreting request context and determining factor importance**.

The deterministic scoring system is responsible for:

1. Applying the generated weights.
2. Combining factor-level suitability values.
3. Calculating the final provider score.
4. Ranking eligible providers.

This separation keeps the recommendation process explainable and allows the final score to be reproduced from the same inputs and weights.

### 7.7 Output

The context-aware weighting stage produces a structured set of weights for the predefined suitability factors.

Example:

    {
        "experience": 0.25,
        "required_skills": 0.25,
        "preferred_skills": 0.10,
        "service_compatibility": 0.15,
        "delivery_compatibility": 0.10,
        "location": 0.05,
        "budget": 0.05,
        "availability": 0.03,
        "reviews": 0.02
    }

The weights are passed to the **Score Aggregation** stage together with the factor-level suitability values.

## 8. Score Calculation and Aggregation

### 8.1 Purpose

Score calculation combines the **factor-level suitability values** with the **context-aware weights** to produce a final suitability score for each eligible provider.

The score provides a consistent and explainable basis for comparing providers.

### 8.2 Score Calculation

For each provider, every suitability factor produces a normalized value between `0` and `1`.

The final provider score is calculated using a weighted sum:

    Final Score = Σ (Factor Suitability × Factor Weight)

For example:

    Final Score =
        (Required Skills × Weight) +
        (Experience × Weight) +
        (Budget × Weight) +
        ...
        (Reviews × Weight)

The same set of factor weights is applied to all eligible providers for a given request.

### 8.3 Weight Normalization

Before score calculation, the factor weights must be normalized so that their total equals `1`.

    Normalized Weight = Factor Weight / Sum of All Factor Weights

This ensures that the final score remains within a consistent range.

When suitability values are also normalized between `0` and `1`, the resulting final provider score is also within the range:

    0 ≤ Final Score ≤ 1

### 8.4 Missing Suitability Values

If a suitability factor cannot be evaluated because relevant optional information is unavailable, the system must not automatically treat the provider as completely unsuitable.

The scoring process should account for unavailable factors without introducing an artificial penalty.

The exact missing-value handling method will be defined during implementation and testing based on the available provider and request data.

### 8.5 Score Interpretation

The final score represents the provider's **relative suitability for the specific request**.

A higher score indicates stronger overall compatibility with the request under the selected context-aware weights.

The score does not represent an absolute quality rating of the provider and should not be interpreted independently of the request context.

### 8.6 Output

The score aggregation stage produces:

- A final suitability score for every eligible provider.
- The individual factor-level values used to calculate the score.
- The weights applied to each factor.

These results are passed to the **Final Ranking and Tie Resolution** stage.

## 9. Final Ranking and Tie Resolution

### 9.1 Purpose

The final ranking stage orders eligible providers according to their calculated suitability scores.

Providers with higher final suitability scores are placed higher in the recommendation list.

### 9.2 Ranking Process

The ranking process follows:

    Eligible Providers
            ↓
    Final Suitability Scores
            ↓
    Sort by Score (Descending)
            ↓
    Ranked Provider List

Providers are sorted in **descending order of final suitability score**.

### 9.3 Tie Resolution

If two or more providers have the same final suitability score, the system applies deterministic tie-breaking rules.

Tie-breaking is based on the underlying suitability results rather than introducing a random ordering.

The tie-breaking order is:

1. Higher match with **required skills and requirements**.
2. Higher **experience** suitability.
3. Higher match with **preferred skills and requirements**.
4. Higher **service compatibility**.
5. Higher **reviews and ratings**.
6. If providers remain tied, use a stable system-level ordering to ensure consistent results.

The tie-breaking rules must not override mandatory eligibility requirements.

### 9.4 Recommendation Limit

After ranking, the system selects the providers to be included in the recommendation output according to the platform's recommendation limit.

Based on the PRD, the system automatically notifies the **top 5 suitable providers**.

Additional suitable providers may remain available as recommendations that the customer can manually approach.

### 9.5 Exact Matches and Alternatives

Providers that satisfy all mandatory requirements are treated as **exact-match recommendations**.

If no suitable exact matches are available, broader or relaxed matches may be presented as **alternatives**.

Alternative providers must be clearly separated from exact matches so that the customer understands that they do not satisfy the original requirements to the same extent.

### 9.6 Output

The final ranking stage produces:

- Ranked eligible providers.
- Final suitability scores.
- Factor-level scoring information for explanation.
- The top recommended providers.
- Alternative providers, when applicable.

The ranked recommendations are then passed to the **Recommendation Explanation** stage.

## 10. Recommendation Explanation

### 10.1 Purpose

The recommendation explanation provides the customer with the main reasons why a provider was recommended.

The explanation is generated from the structured matching results rather than from the final score alone.

### 10.2 Explanation Content

For each recommended provider, the system may highlight:

- Matched required skills and requirements.
- Matched preferred skills and requirements.
- Relevant experience.
- Service and delivery compatibility.
- Location or service-area compatibility.
- Budget compatibility.
- Availability or timing compatibility.
- Relevant reviews and ratings.
- Customer priorities that contributed to the recommendation.

Only factors that materially contributed to the provider's suitability should be highlighted.

### 10.3 Explainability

The explanation should remain consistent with the underlying suitability values and weights.

The system must not claim that a provider satisfies a requirement that was not identified during the matching process.

The final recommendation therefore remains traceable to:

    Request Requirements
            ↓
    Eligibility Results
            ↓
    Suitability Factors
            ↓
    Context-Aware Weights
            ↓
    Final Score
            ↓
    Recommendation Explanation


## 11. Edge Cases and Fallback Handling

### 11.1 No Eligible Providers

If no provider satisfies all mandatory requirements, the system does not produce an exact-match recommendation.

The system may broaden candidate retrieval using valid Knowledge Base relationships and identify alternative providers.

These alternatives must be clearly separated from exact matches.

### 11.2 Few Eligible Providers

If fewer providers are eligible than the recommendation limit, all eligible providers may be recommended.

The system should not lower mandatory eligibility requirements solely to reach the recommendation limit.

### 11.3 Missing Optional Information

Missing optional information must not automatically exclude a provider.

Where possible, the scoring process should continue using the available information without treating missing data as evidence of poor suitability.

### 11.4 Equal Scores

Providers with equal final scores are handled using the deterministic tie-breaking rules defined in Section 9.

### 11.5 No Usable Match

If neither exact nor valid alternative matches can be identified, the system should return a clear no-match result rather than generating unsupported recommendations.

The customer may then modify or broaden the request through the appropriate system flow.

## 12. Testing and Evaluation

### 12.1 Purpose

Testing evaluates whether the provider matching algorithm produces **correct, consistent, explainable, and context-appropriate recommendations**.

Testing will focus on both individual pipeline stages and the complete end-to-end recommendation process.

### 12.2 Functional Testing

Each major algorithm stage will be tested independently:

- Candidate retrieval.
- Eligibility evaluation.
- Suitability evaluation.
- Context-aware weighting.
- Score calculation and aggregation.
- Final ranking and tie resolution.
- Recommendation explanation.
- Edge-case and fallback handling.

Test cases will use predefined service requests and provider profiles with known expected outcomes.

### 12.3 Matching Accuracy

The system will be evaluated using test scenarios representing different combinations of:

- Required and preferred skills.
- Service types and categories.
- Delivery methods.
- Locations and service areas.
- Experience requirements.
- Budget levels.
- Availability and timing requirements.
- Customer priorities.

The expected ranking or eligibility result for each scenario will be compared with the algorithm's output.

### 12.4 Context-Aware Weighting Evaluation

The effect of customer priorities and request context on factor weights will be tested using comparable requests with different priorities.

The evaluation will verify that:

- Relevant factors receive greater importance when appropriate.
- Mandatory requirements remain unaffected by weighting.
- The AI does not directly determine the final provider score.
- The resulting weights are valid and usable by the deterministic scoring system.

### 12.5 Explainability Testing

Recommendation explanations will be checked against the underlying matching results.

The system should be able to identify the main factors contributing to a recommendation without reporting unsupported matches or requirements.

### 12.6 Edge-Case Testing

The algorithm will also be tested for cases including:

- No eligible providers.
- Fewer eligible providers than the recommendation limit.
- Multiple providers with equal scores.
- Missing optional information.
- Budget mismatch.
- No exact matches but valid alternatives.
- No valid matches at all.

### 12.7 Evaluation Output

Testing will produce evidence about:

- Correctness of eligibility decisions.
- Consistency of suitability scoring.
- Stability of ranking.
- Effect of context-aware weighting.
- Correct handling of edge cases.
- Explainability of recommendations.

The detailed test dataset, implementation-specific metrics, and final experimental results will be defined during the implementation and evaluation phase.

## 13. End-to-End Algorithm Flow

### 13.1 Overview

The complete provider matching and recommendation process combines deterministic matching logic with AI-assisted request interpretation and context-aware weighting.

The overall process is:

    Structured Request
            ↓
    Candidate Retrieval
            ↓
    Eligibility Evaluation
            ↓
    Eligible Provider Pool
            ↓
    Suitability Evaluation
            ↓
    Context-Aware Weighting
            ↓
    Score Calculation and Aggregation
            ↓
    Final Ranking and Tie Resolution
            ↓
    Recommendation Explanation
            ↓
    Ranked Provider Recommendations

### 13.2 Detailed Flow

1. **Receive Structured Request**

   The system receives the confirmed structured request containing service requirements, delivery preferences, location, skills, experience, budget, timing, and customer priorities.

2. **Retrieve Candidate Providers**

   Potentially relevant providers are retrieved using service, skill, delivery, location, availability, and Matching Knowledge Base relationships.

3. **Evaluate Eligibility**

   Each candidate provider is checked against all mandatory requirements.

   Providers that fail any mandatory requirement are excluded from the exact-match pool.

4. **Evaluate Suitability**

   Eligible providers are evaluated across the predefined suitability factors.

5. **Determine Context-Aware Weights**

   AI analyzes the confirmed request context and customer priorities and determines the relative importance of the predefined suitability factors.

6. **Calculate Final Scores**

   The deterministic scoring system combines the suitability values and context-aware weights to calculate a final score for each eligible provider.

7. **Rank Providers**

   Providers are ordered by final suitability score. Deterministic tie-breaking rules are applied when necessary.

8. **Generate Recommendations**

   The highest-ranked providers are selected according to the platform's recommendation limit. Based on the PRD, the top 5 suitable providers are automatically notified.

9. **Generate Explanations**

   The system provides the main factors contributing to each recommendation based on the underlying matching results.

10. **Handle Alternatives and Edge Cases**

    If exact matches are insufficient or unavailable, the system applies the defined fallback logic and presents valid alternatives separately.

### 13.3 Algorithm Boundary

The algorithm ends when the ranked provider recommendations and their explanations are produced.

The algorithm does not make the final provider selection. The customer remains responsible for reviewing the recommendations and selecting the provider.

### 13.4 Complete Pipeline

    Request Understanding and Structuring
                    ↓
        Candidate Retrieval
                    ↓
        Mandatory Eligibility
                    ↓
        Suitability Evaluation
                    ↓
       Context-Aware Weighting
                    ↓
         Score Aggregation
                    ↓
        Final Ranking
                    ↓
     Recommendation Explanation
                    ↓
       Provider Recommendations
                    ↓
        Customer Final Selection