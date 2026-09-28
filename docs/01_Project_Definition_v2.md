# Project Definition Document
**Project Name:** Intelligent Service Request and Provider Recommendation Platform


**Version:** 2.0


**Status:** Draft


**Author:** Bhavik Parmar


# Table of Contents

1. [Introduction](#1-introduction)
   - [1.1 Overview](#11-overview)
   - [1.2 Background](#12-background)

2. [Problem Statement](#2-problem-statement)
   - [2.1 Customer Challenges](#21-customer-challenges)
   - [2.2 Service Provider Challenges](#22-service-provider-challenges)
   - [2.3 Marketplace Challenges](#23-marketplace-challenges)
   - [2.4 Local Service Discovery Challenges](#24-local-service-discovery-challenges)
   - [2.5 Research Gap](#25-research-gap)

3. [Vision and Mission](#3-vision-and-mission)
   - [3.1 Vision](#31-vision)
   - [3.2 Mission](#32-mission)

4. [Project Objectives](#4-project-objectives)
   - [4.1 Product Objectives](#41-product-objectives)
   - [4.2 Technical Objectives](#42-technical-objectives)
   - [4.3 Research Objectives](#43-research-objectives)
   - [4.4 Objective Hierarchy](#44-objective-hierarchy)

5. [Product Philosophy](#5-product-philosophy)
   - [5.1 The Platform Assists Rather Than Replaces Human Decision-Making](#51-the-platform-assists-rather-than-replaces-human-decision-making)
   - [5.2 AI Is Used Where Natural-Language Understanding Is Required](#52-ai-is-used-where-natural-language-understanding-is-required)
   - [5.3 Customer Effort Should Be Minimized Without Reducing Information Quality](#53-customer-effort-should-be-minimized-without-reducing-information-quality)
   - [5.4 Recommendations Must Be Explainable](#54-recommendations-must-be-explainable)
   - [5.5 Suitability Should Be Prioritized Over Popularity](#55-suitability-should-be-prioritized-over-popularity)
   - [5.6 Recommendations Should Be Context-Aware and Personalized](#56-recommendations-should-be-context-aware-and-personalized)
   - [5.7 Recommendation Decisions Should Be Based on Measurable Criteria](#57-recommendation-decisions-should-be-based-on-measurable-criteria)
   - [5.8 Information Quality Should Be Improved Before Provider Ranking](#58-information-quality-should-be-improved-before-provider-ranking)
   - [5.9 The Recommendation Engine Should Remain Modular and Independently Evaluable](#59-the-recommendation-engine-should-remain-modular-and-independently-evaluable)
   - [5.10 Efficiency and Practical Constraints Should Influence System Design](#510-efficiency-and-practical-constraints-should-influence-system-design)
   - [5.11 Trust Should Be Supported Through Transparency](#511-trust-should-be-supported-through-transparency)
   - [5.12 Product Philosophy Summary](#512-product-philosophy-summary)

6. [Project Scope](#6-project-scope)
   - [6.1 In Scope](#61-in-scope)
   - [6.2 Out of Scope](#62-out-of-scope)
   - [6.3 Future Scope](#63-future-scope)

7. [Stakeholders and Users](#7-stakeholders-and-users)
   - [7.1 Customers](#71-customers)
   - [7.2 Service Providers](#72-service-providers)
   - [7.3 Platform Administration](#73-platform-administration)
   - [7.4 Other Stakeholders](#74-other-stakeholders)
   - [7.5 Stakeholder Summary](#75-stakeholder-summary)

8. [High-Level Product Workflow](#8-high-level-product-workflow)
   - [8.1 End-to-End Service Acquisition Workflow](#81-end-to-end-service-acquisition-workflow)
   - [8.2 Complete High-Level Workflow Diagram](#82-complete-high-level-workflow-diagram)
   - [8.3 AI-Assisted Requirement Refinement Workflow](#83-ai-assisted-requirement-refinement-workflow)
   - [8.4 Provider Recommendation Workflow](#84-provider-recommendation-workflow)
   - [8.5 Provider Participation Workflow](#85-provider-participation-workflow)
   - [8.6 Customer Decision-Making Workflow](#86-customer-decision-making-workflow)
   - [8.7 Decision-Making Responsibilities](#87-decision-making-responsibilities)
   - [8.8 Core Workflow Principles](#88-core-workflow-principles)

9. [Product Differentiators and Innovation](#9-product-differentiators-and-innovation)
   - [9.1 Key Product Differentiators](#91-key-product-differentiators)
   - [9.2 Innovation of the Proposed Approach](#92-innovation-of-the-proposed-approach)
   - [9.3 Summary](#93-summary)

10. [Assumptions and Risks](#10-assumptions-and-risks)
    - [10.1 Key Assumptions](#101-key-assumptions)
    - [10.2 Key Risks and Limitations](#102-key-risks-and-limitations)
    - [10.3 Risk Mitigation Approach](#103-risk-mitigation-approach)

11. [Success Criteria](#11-success-criteria)
    - [11.1 Product Success Criteria](#111-product-success-criteria)
    - [11.2 Technical Success Criteria](#112-technical-success-criteria)
    - [11.3 Recommendation Quality Criteria](#113-recommendation-quality-criteria)
    - [11.4 Explainability Success Criteria](#114-explainability-success-criteria)
    - [11.5 Research Success Criteria](#115-research-success-criteria)
    - [11.6 Overall Success of the Project](#116-overall-success-of-the-project)

12. [Conclusion](#12-conclusion)



# 1. Introduction



## 1.1 Overview



Digital service marketplaces have significantly transformed the way individuals and businesses discover professional services. Over the past decade, platforms such as Upwork, Fiverr, Thumbtack, and TaskRabbit have simplified the process of connecting customers with freelancers and service providers through centralized online marketplaces. These platforms have demonstrated that digital technologies can substantially reduce geographical barriers and improve access to professional expertise.



Despite these advancements, the overall process of finding an appropriate service provider remains largely manual. Customers are expected to formulate complete service requests, search through numerous provider profiles, evaluate portfolios, compare quotations, and ultimately decide which provider best satisfies their requirements. At the same time, service providers continuously search for relevant opportunities, often competing against many other providers regardless of their actual suitability for a specific request.



This traditional workflow places significant responsibility on both customers and providers, requiring considerable time and effort before any actual service can begin. Furthermore, many customers lack the technical knowledge required to describe their requirements precisely, often resulting in incomplete service requests, misunderstanding between both parties, and inaccurate quotations.



Recent advances in Artificial Intelligence, particularly in Natural Language Processing (NLP) and Large Language Models (LLMs), provide an opportunity to rethink how service marketplaces operate. Instead of functioning solely as passive platforms that connect buyers and sellers, modern systems can actively assist users by understanding natural language, identifying missing information, and guiding customers towards better decisions.



The proposed platform introduces a fundamentally different approach to service discovery.



Rather than requiring customers to manually search through hundreds of provider profiles, the platform actively assists them throughout the entire service acquisition process.



Customers begin by describing their requirements naturally, just as they would explain them to another person. The platform then analyzes the request, identifies missing information, asks only the questions necessary to improve understanding, and transforms the conversation into a structured service specification.



Once the request has been refined, the platform employs a deterministic recommendation pipeline that evaluates service providers based on measurable criteria such as technical expertise, geographical proximity, availability, experience, customer priorities, and portfolio relevance. Instead of simply presenting a list of providers, the platform explains why each provider was recommended, enabling customers to make informed hiring decisions with greater confidence.



By combining AI-assisted requirement analysis with explainable recommendation algorithms, the platform aims to reduce ambiguity, minimize manual effort, improve recommendation quality, and create a more efficient experience for both customers and service providers.





## 1.2 Background



Digital service marketplaces have become one of the most widely adopted methods for connecting customers with professional service providers. Platforms such as Upwork and Fiverr have transformed the freelance industry by enabling customers to hire remote professionals from around the world, while platforms like TaskRabbit and Thumbtack have focused on connecting users with local service providers for location-dependent tasks.



Although these platforms have successfully digitized service discovery, the underlying workflow has changed very little over the years. Most existing platforms still rely on a traditional marketplace model in which customers manually create service requests, providers manually search for relevant opportunities or submit proposals, and customers manually compare quotations before selecting a provider.



This workflow places the responsibility of decision-making almost entirely on the users. Customers are expected to understand their own requirements, identify suitable providers, compare multiple proposals, and evaluate technical qualifications without receiving meaningful guidance from the platform itself. Similarly, service providers often spend considerable time browsing and applying for projects that may not align with their expertise or availability.



Recent advances in Artificial Intelligence provide an opportunity to redefine this interaction model. Rather than functioning solely as a passive intermediary between customers and providers, modern service platforms can actively participate in the service acquisition process by assisting users throughout their decision-making journey.



The platform proposed in this project adopts this new paradigm. Instead of relying on manual searching and keyword-based matching, it combines AI-assisted requirement understanding with deterministic recommendation algorithms to provide personalized, explainable, and context-aware provider recommendations.



This shift transforms the platform from a traditional marketplace into an intelligent decision-support system that actively helps customers describe their needs, improves the quality of service requests, reduces unnecessary communication, and recommends providers based on measurable suitability rather than simple keyword matching or popularity.





# 2. Problem Statement



The process of finding suitable service providers remains inefficient despite the rapid growth of digital service marketplaces. Although numerous platforms exist for connecting customers with professionals, the overall experience still relies heavily on manual effort from both customers and service providers. Existing systems primarily function as intermediaries that facilitate communication but provide little assistance throughout the decision-making process.



As a result, both customers and service providers frequently experience unnecessary delays, miscommunication, and inefficient matching. These limitations become even more evident for location-dependent services where geographical proximity, provider availability, and service urgency play a significant role in selecting an appropriate provider.



The following sections summarize the primary challenges that motivate the development of the proposed Intelligent Decision-Support System.



---



## 2.1 Customer Challenges



Customers often possess a clear understanding of the problem they need to solve but lack the technical knowledge required to describe it effectively. Consequently, service requests are frequently incomplete, ambiguous, or missing important information that providers require before preparing accurate quotations.



Some of the most common challenges include:



- Difficulty describing technical requirements.

- Uncertainty regarding what information should be included in a service request.

- Receiving quotations that differ significantly because providers interpret the request differently.

- Spending considerable time searching through numerous provider profiles.

- Difficulty comparing providers with different experience levels, pricing models, and portfolios.

- Limited confidence when selecting the most appropriate provider.



These challenges often increase the time required to complete even simple service requests and may result in poor hiring decisions.



---



## 2.2 Service Provider Challenges



Service providers face a different set of challenges.



Rather than receiving highly relevant opportunities, providers often spend significant time browsing through large numbers of service requests, many of which fall outside their expertise, geographical service area, pricing expectations, or current availability.



Common challenges include:



- Receiving irrelevant job opportunities.

- Spending excessive time searching for suitable requests.

- Competing with providers whose expertise may not match the customer's actual requirements.

- Preparing quotations for incomplete or poorly defined requests.

- Difficulty assessing customer expectations due to missing information.



These issues reduce productivity and increase the amount of time spent on activities that do not contribute to successful service delivery.



---



## 2.3 Marketplace Challenges



Traditional service marketplaces primarily focus on connecting customers and providers rather than actively assisting them throughout the service acquisition process.



Most existing platforms:



- Rely heavily on keyword-based searching.

- Require customers to manually compare providers.

- Require providers to manually discover suitable opportunities.

- Offer limited support in refining customer requirements.

- Provide little or no explanation regarding why providers are recommended.

- Frequently prioritize popularity or historical activity over actual suitability.



As a result, the overall matching process remains largely manual despite advances in recommendation technologies.



---



## 2.4 Local Service Discovery Challenges



One of the major motivations behind this project is the limited availability of effective platforms for discovering reliable offline service providers in Hungary.



While several international platforms successfully support remote freelance services, finding trusted local professionals such as electricians, plumbers, painters, mechanics, cleaners, or technicians often depends on personal recommendations, social media groups, or fragmented local websites.



These approaches introduce several problems:



- Limited provider verification.

- Inconsistent service quality.

- Lack of transparent comparison.

- No intelligent recommendation mechanism.

- Difficulty identifying providers based on proximity and availability.



An intelligent recommendation platform designed specifically to support both local and remote services can significantly improve this experience.



---



## 2.5 Research Gap



Although modern Artificial Intelligence technologies have made significant progress in understanding natural language, relatively few service marketplaces utilize these capabilities to improve the quality of service requests before the matching process begins.



Similarly, many existing recommendation systems provide provider suggestions without explaining how recommendations were generated or allowing customers to understand the reasoning behind them.



This project addresses these limitations by introducing an Intelligent Decision-Support System that combines:



- AI-assisted requirement refinement,

- structured service request generation,

- deterministic provider recommendation algorithms,

- explainable recommendation mechanisms,

- and automatic provider discovery.



Rather than replacing human decision-making, the proposed system aims to support both customers and providers by reducing ambiguity, minimizing manual effort, and improving the overall quality of service matching.



# 3. Vision and Mission
## 3.1 Vision



To become an intelligent decision-support system that transforms the way customers discover, evaluate, and select suitable service providers.



The long-term vision of the platform is to move beyond the traditional service marketplace model, where users are primarily responsible for searching, filtering, and comparing providers. Instead, the platform should actively support users throughout the service acquisition process by understanding customer needs, reducing ambiguity, identifying suitable providers, and providing transparent reasoning behind its recommendations.

The platform is intended to support both location-dependent and remote professional services. This enables a broader service discovery model in which the same intelligent decision-support principles can be applied to services ranging from local home maintenance and repair to digital and professional services.

Ultimately, the platform should reduce the effort and uncertainty involved in finding an appropriate service provider while preserving the customer's control over the final hiring decision.

## 3.2 Mission

The mission of the platform is to improve service discovery and provider selection by combining AI-assisted requirement understanding with deterministic and explainable recommendation algorithms.

The platform will assist customers by allowing them to describe their requirements in natural language and guiding them toward a more complete and structured service request. Once sufficient information has been collected, the system will identify and evaluate suitable service providers using measurable criteria relevant to the specific request.

Rather than replacing customer decision-making, the platform will support it by:

- reducing the effort required to describe and refine service requirements;
- reducing the need for customers to manually search through large numbers of provider profiles;
- automatically identifying and notifying the most suitable providers;
- helping providers receive opportunities that are more relevant to their expertise, location, and availability;
- providing customers with transparent explanations for provider recommendations; and
- maintaining customer control over provider selection and the final hiring decision.

The mission of the platform is therefore not simply to connect customers and service providers, but to make the process of connecting them more informed, efficient, transparent, and context-aware.


# 4. Project Objectives

The overall objective of this project is to design and develop an Intelligent Decision-Support System that improves the process of connecting customers with suitable service providers.

The system is intended to address the limitations of traditional service marketplaces by assisting customers in expressing their requirements, improving the quality and completeness of service requests, and recommending suitable providers through an explainable and context-aware recommendation process.

To define the project more clearly, the objectives are divided into product, technical, and research objectives.

## 4.1 Product Objectives

The product objectives define the practical outcomes that the platform should provide for its users.

The platform should:

* enable customers to describe their service requirements using natural language;
* identify important missing information when a submitted request is incomplete or ambiguous;
* guide customers through requirement refinement by asking relevant clarification questions;
* transform refined customer requirements into structured service specifications;
* allow customers to specify their priorities when selecting a service provider, such as quality, cost, speed, experience, or geographical proximity;
* maintain sufficiently detailed provider profiles containing information relevant to service matching;
* automatically identify and recommend suitable providers for each service request;
* notify selected providers instead of requiring customers to manually contact large numbers of providers;
* allow recommended providers to review service requests and submit quotations;
* support communication between customers and providers during the service acquisition process;
* allow customers to evaluate and compare received quotations before making a hiring decision;
* support the creation of a service contract after a provider has been selected; and
* allow both customers and providers to review each other after the successful completion of a service.

The platform should improve the efficiency of service discovery without removing human decision-making from the process. The customer must retain control over whether to accept a recommendation and which provider to ultimately hire.

## 4.2 Technical Objectives

The technical objectives define the main system capabilities and engineering principles required to support the product.

The system should:

* implement AI-assisted analysis for understanding unstructured customer service descriptions;
* use AI primarily for tasks involving natural-language understanding and requirement refinement rather than delegating the entire matching process to a language model;
* convert relevant information extracted from customer requests into a structured representation that can be processed by deterministic algorithms;
* implement a modular provider recommendation pipeline;
* retrieve and filter providers based on essential eligibility requirements;
* rank eligible providers using multiple measurable and context-relevant criteria;
* support context-aware recommendation logic, allowing the importance of ranking criteria to vary according to the characteristics of the requested service;
* generate understandable explanations describing the main factors that influenced provider recommendations;
* avoid unnecessary AI model requests when structured information or deterministic algorithms can perform the required operation;
* maintain a modular system architecture that allows the recommendation engine to evolve independently from other marketplace functionality; and
* support the future integration of additional service categories, recommendation factors, and system capabilities.

The technical design should prioritize transparency, reproducibility, efficiency, and maintainability.

## 4.3 Research Objectives

The research objectives define the areas of technical investigation that will form the primary academic contribution of the project and the accompanying bachelor's thesis.

The project aims to:

* investigate how AI-assisted requirement refinement can improve the quality and completeness of customer service requests;
* design a multi-stage provider recommendation process that separates natural-language understanding from deterministic provider matching and ranking;
* investigate the effectiveness of using multiple provider and request-related criteria when determining provider suitability;
* design an explainable recommendation mechanism that provides users with understandable reasons for provider recommendations;
* investigate the role of customer-specific priorities in personalizing provider rankings;
* evaluate whether requirement refinement improves the quality of subsequent provider recommendations;
* evaluate the performance and practical suitability of locally hosted language models for service request analysis; and
* evaluate the effectiveness, efficiency, and limitations of the proposed recommendation approach.

The project does not treat the use of an LLM itself as the primary research contribution. Instead, the primary contribution is expected to arise from the design and evaluation of the overall decision-support and recommendation process, with AI serving as one component responsible for interpreting unstructured user input.

## 4.4 Objective Hierarchy

The relationship between the three groups of objectives can be summarized as follows:

```mermaid
flowchart TD
    A[Overall Project Objective] --> B[Product Objectives]
    A --> C[Technical Objectives]
    A --> D[Research Objectives]

    B --> B1[Improve service discovery]
    B --> B2[Reduce customer effort]
    B --> B3[Improve provider relevance]

    C --> C1[AI-assisted requirement analysis]
    C --> C2[Structured request representation]
    C --> C3[Explainable recommendation pipeline]

    D --> D1[Evaluate requirement refinement]
    D --> D2[Evaluate recommendation effectiveness]
    D --> D3[Evaluate explainability and efficiency]
```

Together, these objectives ensure that the project is approached simultaneously as a practical software product and as an engineering research problem. The product objectives define the value provided to users, the technical objectives define the capabilities required to deliver that value, and the research objectives define the aspects that will later be investigated and evaluated within the bachelor's thesis.

# 5. Product Philosophy

The proposed platform is designed as an Intelligent Decision-Support System rather than a conventional service marketplace or a fully automated AI system.

Its purpose is not to replace human decision-making or make hiring decisions on behalf of customers. Instead, the platform should reduce unnecessary effort, improve the quality of available information, and provide transparent recommendations that support customers and service providers throughout the service acquisition process.

The following principles define the fundamental philosophy of the product and should guide future product, technical, and design decisions.

## 5.1 The Platform Assists Rather Than Replaces Human Decision-Making

The platform may analyze service requirements, identify suitable providers, rank candidates, and explain its recommendations. However, the final decision to select and hire a service provider must remain with the customer.

A recommendation represents a decision-support mechanism rather than an automatic hiring decision. Customers should be able to review the recommended providers, consider their quotations and other relevant information, and make the final selection themselves.

This principle ensures that automation improves the decision-making process without removing user control.

## 5.2 AI Is Used Where Natural-Language Understanding Is Required

Artificial Intelligence should be used selectively rather than being responsible for every stage of the platform.

The primary role of AI is to assist with tasks that are difficult to solve effectively using purely deterministic logic, particularly understanding unstructured customer input and identifying missing or ambiguous information in service requests.

For example, a customer may write:

> "I need someone to renovate my bathroom."

This description contains useful information but may not provide enough detail to identify the most suitable providers. AI-assisted analysis can help identify relevant information and determine which additional details should be requested from the customer.

Once the required information has been collected and represented in a structured format, subsequent operations should rely primarily on deterministic algorithms wherever practical.

This approach is intended to:

* reduce dependence on expensive or computationally demanding AI models;
* improve consistency and reproducibility;
* reduce unnecessary model requests;
* provide greater control over the recommendation process; and
* make the system easier to evaluate and explain.

AI is therefore an assisting component of the Intelligent Decision-Support System rather than the sole decision-making mechanism.

## 5.3 Customer Effort Should Be Minimized Without Reducing Information Quality

The platform should not attempt to collect every possible piece of information from the customer.

Excessive forms and unnecessary questions can increase friction and discourage users from completing a service request. Instead, the system should identify the information that is relevant to understanding a specific request and ask for clarification only when necessary.

The objective is to collect sufficient information to support meaningful provider recommendations while minimizing unnecessary customer effort.

This principle can be summarized as:

> Ask for the information necessary to make a better decision, not simply all available information.

## 5.4 Recommendations Must Be Explainable

The platform should not present provider recommendations as unexplained or opaque results.

Customers should be able to understand the main factors that contributed to a provider's recommendation. For example, a recommendation may be influenced by:

* relevant skills and expertise;
* experience with similar services;
* geographical proximity;
* current availability;
* compatibility with the customer's budget;
* portfolio relevance;
* ratings and reviews;
* customer-defined priorities.

The explanation does not need to expose every internal calculation or algorithmic parameter. Instead, it should communicate the most relevant reasons why a particular provider is considered suitable.

Explainability is important for building user trust and also supports the academic evaluation of the recommendation process.

## 5.5 Suitability Should Be Prioritized Over Popularity

A highly popular provider is not necessarily the most suitable provider for a particular service request.

The recommendation process should therefore evaluate the relationship between the specific request and each individual provider rather than relying primarily on general popularity, visibility, or historical platform activity.

For example, a newly registered provider with highly relevant skills, appropriate availability, and close geographical proximity may be more suitable for a particular request than a highly rated provider who is unavailable or specializes in unrelated services.

The recommendation engine should prioritize measurable suitability in the context of the current request.

## 5.6 Recommendations Should Be Context-Aware and Personalized

Different types of services require different evaluation criteria.

For an urgent local repair, geographical proximity and availability may be particularly important. For a remote software development project, technical skills, relevant experience, and portfolio quality may carry greater importance.

Similarly, different customers may value different outcomes. One customer may prioritize speed, while another may prioritize quality, experience, or cost.

The recommendation process should therefore consider both:

* the context and characteristics of the requested service; and
* the priorities expressed by the individual customer.

The importance of recommendation factors should not necessarily remain fixed across every service category and request.

## 5.7 Recommendations Should Be Based on Measurable Criteria

The recommendation process should rely on information that can be represented, evaluated, and justified.

Potential recommendation factors may include:

* skill compatibility;
* relevant experience;
* portfolio relevance;
* geographical compatibility;
* availability;
* budget compatibility;
* ratings and reviews;
* verification status;
* service preferences; and
* customer priorities.

The exact criteria and their importance will be defined later in the Recommendation Engine Specification.

This principle ensures that the recommendation process remains transparent and can be systematically evaluated.

## 5.8 The System Should Improve Information Before Making Recommendations

A provider recommendation is only as useful as the information on which it is based.

The platform should therefore not immediately attempt to match a vague or incomplete request with service providers. When important information is missing, the system should first attempt to improve the request through requirement analysis and clarification.

The intended flow is:

```mermaid
flowchart TD
    A[Customer Describes Service Need] --> B[Analyze Request]
    B --> C{Sufficient Information?}

    C -->|No| D[Request Relevant Clarification]
    D --> B

    C -->|Yes| E[Generate Structured Service Request]
    E --> F[Retrieve Suitable Provider Candidates]
    F --> G[Filter and Rank Providers]
    G --> H[Generate Explainable Recommendations]
```

This principle places information quality before recommendation quality.

## 5.9 The Recommendation Engine Should Remain Modular

The recommendation engine represents a core component of the proposed Intelligent Decision-Support System.

It should therefore be designed as a distinct module with clearly defined inputs and outputs rather than being tightly coupled to user-interface or general marketplace functionality.

This separation should make it easier to:

* test and evaluate the recommendation process independently;
* modify or improve ranking logic;
* introduce additional recommendation factors;
* compare different algorithmic approaches; and
* potentially reuse the recommendation component in other service-discovery systems.

The modular design also supports the thesis by allowing the recommendation engine to be treated as a distinct engineering and research component.

## 5.10 Efficiency and Practicality Are Core Requirements

The system is intended to operate within realistic computational constraints.

The design should therefore avoid unnecessary use of computationally expensive AI operations when deterministic algorithms can perform the same task more efficiently and predictably.

For example, once a service request has been converted into structured information, changes to individual fields such as budget, deadline, or location should not necessarily require the entire request to be analyzed again by an AI model.

The platform should instead reuse existing structured information whenever possible and execute only the processing required for the changed information.

This principle supports faster response times, lower computational requirements, and a more practical system architecture.

## 5.11 Trust and Transparency Should Be Built Into the Decision Process

The usefulness of a recommendation depends not only on its technical quality but also on whether users understand and trust the system that generated it.

The platform should therefore communicate clearly when it is:

* analyzing a customer's request;
* requesting additional information;
* recommending providers; or
* explaining factors that influenced a recommendation.

Users should remain aware that recommendations are decision-support outputs based on available information and measurable criteria rather than guarantees of service quality or outcomes.

Trust should be developed through transparency, understandable system behavior, and meaningful explanations rather than by presenting the system as infallible.

## 5.12 Product Philosophy Summary

The philosophy of the proposed platform can be summarized through the following principles:

1. The platform supports human decision-making rather than replacing it.
2. AI is used selectively for natural-language understanding and related tasks.
3. Customer effort should be minimized while maintaining sufficient information quality.
4. Recommendations must be explainable.
5. Suitability should be prioritized over popularity.
6. Recommendations should be context-aware and personalized.
7. Recommendation decisions should rely on measurable criteria.
8. Information quality should be improved before provider ranking begins.
9. The recommendation engine should remain modular and independently evaluable.
10. Efficiency and practical implementation constraints should influence system design.
11. Trust should be supported through transparency and understandable system behavior.

These principles form the foundation for the product requirements, system architecture, and Recommendation Engine Specification that will be defined in subsequent project documents.


# 6. Project Scope

The proposed Intelligent Decision-Support System is designed to support the process of service discovery, requirement refinement, provider recommendation, provider selection, and service completion.

The scope of the project is intentionally defined to focus on the core decision-support and provider recommendation process. While a complete commercial service marketplace could include many additional features, not all of these are necessary to achieve the objectives of this project or to evaluate its primary research contribution.

The following sections define the functionality included within the project, the functionality intentionally excluded from the current implementation, and areas that may be considered for future development.

## 6.1 In Scope

The project will include the core functionality required to support the complete service acquisition workflow from an initial customer request to the completion of a service and the exchange of reviews.

The main functional areas included in the project scope are described below.

### User Registration and Authentication

The platform will support separate customer and service provider accounts.

The system will include functionality for:

- user registration;
- authentication and login;
- email verification;
- basic account and profile management; and
- role-based access to relevant platform functionality.

### Customer Service Requests

Customers will be able to create service requests by initially describing their needs using natural language.

The system will support:

- free-text service descriptions;
- collection of additional request-related information;
- image uploads where relevant to the requested service;
- budget and deadline information where applicable; and
- the specification of customer priorities relevant to provider selection.

The exact information required for a request may vary according to the characteristics of the requested service.

### AI-Assisted Requirement Analysis and Refinement

The platform will analyze customer-provided service descriptions to identify relevant information and detect important missing or ambiguous details.

The system will support:

- analysis of unstructured customer descriptions;
- identification of potentially missing information;
- generation of relevant clarification questions;
- collection of customer responses; and
- refinement of the service request before provider recommendation begins.

AI will primarily be used as an assisting component for understanding and refining unstructured information.

### Structured Service Request Generation

Once sufficient information has been collected, the platform will convert the relevant request information into a structured representation that can be used by the provider recommendation process.

The structured representation will contain the information required for subsequent filtering, matching, ranking, and recommendation operations.

### Provider Profile and Service Information

Service providers will be able to create and maintain profiles containing information relevant to service matching.

This information may include:

- professional biography;
- skills and areas of expertise;
- previous experience;
- portfolio items and previous work;
- relevant certifications;
- geographical location and service areas;
- availability status;
- optional minimum charges or pricing expectations;
- supported languages; and
- ratings and reviews when available.

The platform will require providers to complete the information considered essential for meaningful recommendations before they become eligible to receive service opportunities.

### Provider Recommendation and Ranking

The provider recommendation process represents the primary decision-support component of the project.

The system will:

- retrieve potential provider candidates;
- filter providers according to essential eligibility requirements;
- evaluate eligible providers using multiple relevant criteria;
- rank providers according to their suitability for the specific request;
- consider customer priorities where applicable;
- generate a limited set of recommended providers; and
- provide understandable explanations for the resulting recommendations.

The recommendation process will be designed as a modular and independently evaluable component of the overall system.

### Provider Notifications and Quotations

Rather than requiring customers to manually contact large numbers of providers, the system will proactively notify a selected group of suitable providers.

Recommended providers will be able to:

- review the relevant service request;
- decide whether to respond to the opportunity;
- submit a quotation;
- edit a quotation within the rules defined by the system; and
- communicate with the customer.

### Customer–Provider Communication

The platform will support communication between customers and providers after a relevant service opportunity has been established.

This communication is intended to support:

- clarification of service requirements;
- discussion of quotations;
- coordination before service delivery; and
- other information directly related to the requested service.

### Provider Selection and Contract Creation

After receiving one or more quotations, the customer will be able to review the available options and select a provider.

The platform will support the creation of a service contract representing the agreement between the selected customer and provider.

The exact legal and contractual structure of the agreement is outside the scope of the current project. Within the system, the contract will primarily function as a structured record of the agreed service relationship.

### Service Completion and Reviews

After a service has been completed, the platform will support a mechanism through which customers and service providers can review each other.

Review information may contribute to future reputation-related functionality and may also serve as an input to provider evaluation and recommendation where appropriate.

The detailed visibility, timing, anonymity, and moderation rules for reviews will be defined later as part of the Product Requirements Document.

---

## 6.2 Out of Scope

The following functionality is intentionally excluded from the current project scope.

### Payment Processing

The platform will not process financial transactions directly.

This includes:

- payment gateway integration;
- escrow functionality;
- payment protection mechanisms;
- refunds;
- invoicing;
- tax handling; and
- financial dispute resolution.

Customers and providers may agree on payment arrangements independently of the platform.

### Legal Contract Enforcement

The platform may support the creation and storage of a structured service agreement, but it will not act as a legal authority or enforce contractual obligations.

The project will not implement:

- legal contract verification;
- automated legal compliance checks;
- legal dispute resolution; or
- enforcement of service agreements.

### Subscription and Monetization Systems

Commercial marketplace functionality such as:

- provider subscriptions;
- premium accounts;
- advertising;
- promoted provider listings;
- platform commissions; or
- other monetization mechanisms

is outside the scope of the current project.

### Advanced Administration and Moderation

Basic administrative capabilities may eventually be necessary to operate the platform. However, the development of a comprehensive administration system is not a primary focus of this project.

Advanced functionality such as:

- large-scale content moderation;
- complex fraud detection;
- automated dispute management;
- detailed financial administration; and
- enterprise-level platform analytics

is outside the current scope.

### Guaranteed Recommendation Accuracy

The platform will provide decision support and recommendations based on available information and defined evaluation criteria.

It will not guarantee that a recommended provider will successfully complete a service or that the recommendation represents an objectively perfect hiring decision.

The quality of recommendations may be affected by factors such as incomplete information, inaccurate profiles, limited provider availability, and the size and quality of the available provider pool.

---

## 6.3 Future Scope

The proposed system is designed to provide a foundation for future expansion beyond the functionality implemented within this project.

Potential future developments may include:

- integrated payment processing;
- escrow and payment protection mechanisms;
- digital invoicing;
- subscription and monetization models;
- advanced provider verification;
- automated fraud and anomaly detection;
- dispute management mechanisms;
- calendar and scheduling integration;
- more advanced personalization;
- learning-based recommendation approaches;
- additional AI-assisted features;
- multilingual expansion;
- mobile applications;
- expanded geographical coverage; and
- integration with external service and identity-verification systems.

These potential developments are not part of the current implementation but demonstrate how the proposed platform could evolve into a broader service-discovery ecosystem.

The current project will remain focused on establishing and evaluating the core Intelligent Decision-Support and provider recommendation functionality.

# 7. Stakeholders and Users

The proposed platform involves multiple groups with different roles, responsibilities, and interests.

For the purposes of this project, a distinction is made between **users**, who directly interact with the platform to achieve their service-related objectives, and **stakeholders**, who have an interest in the development, operation, evaluation, or outcomes of the system.

The primary users of the platform are customers and service providers. Platform administration represents a supporting system role and is considered separately from the primary service-acquisition workflow.

## 7.1 Customers

Customers are individuals or organizations seeking a service provider.

Their primary objective is to describe a service need, receive relevant assistance and recommendations, evaluate available quotations, and select an appropriate provider.

Within the scope of the platform, customers may:

- register and authenticate;
- verify their email address;
- create and maintain a profile;
- describe service requirements using natural language;
- provide additional information requested during requirement refinement;
- upload relevant images or other request-related information;
- specify budgets, deadlines, and priorities where applicable;
- receive provider recommendations and explanations;
- communicate with recommended providers;
- review and compare quotations;
- select a provider;
- create or confirm a service contract;
- track relevant service progress and status; and
- submit a review after service completion.

Customers remain responsible for the final provider selection and are not required to accept the highest-ranked recommendation.

## 7.2 Service Providers

Service providers are individuals or organizations offering professional services through the platform.

Their primary objective is to receive relevant service opportunities and respond to requests that match their expertise, service area, availability, and other relevant characteristics.

Within the scope of the platform, service providers may:

- register and authenticate;
- verify their email address;
- create and maintain a professional profile;
- define their skills and areas of expertise;
- provide information regarding previous experience;
- upload portfolio items or examples of previous work;
- provide relevant certifications where applicable;
- define geographical service areas;
- specify availability information;
- provide optional pricing or minimum charge information;
- define supported languages;
- receive relevant service opportunity notifications;
- review service requests;
- submit or edit quotations within defined system rules;
- communicate with customers;
- participate in service contracts; and
- submit reviews after service completion.

Providers should maintain sufficiently complete and accurate profiles to remain eligible for meaningful provider recommendations.

## 7.3 Platform Administration

Platform administration represents the role responsible for supporting the operation and integrity of the system.

The administration role is not considered a primary focus of the project's recommendation workflow. However, some level of administrative capability may be required to manage the platform and its users.

Potential administrative responsibilities may include:

- managing user accounts;
- reviewing provider information;
- managing service categories;
- responding to reports or inappropriate content;
- monitoring basic system activity; and
- supporting the maintenance of data quality.

The detailed design and implementation of an advanced administrative system are outside the current project scope.

## 7.4 Other Stakeholders

In addition to the direct users of the platform, several other stakeholders are relevant to the project.

### Project Author

The project author is responsible for the design, development, implementation, testing, and evaluation of the proposed system.

The author is also responsible for documenting the engineering and research processes associated with the bachelor's thesis.

### Academic Supervisor and University

The academic supervisor and university are stakeholders in the successful completion and academic evaluation of the project.

Their primary interest relates to:

- the technical and academic quality of the work;
- the validity of the research objectives and evaluation methods;
- the quality of the implemented system; and
- compliance with applicable academic requirements.

### Future Platform Operators

Although the system is initially developed as part of an academic project, any future operator or maintainer of the platform would have an interest in its reliability, maintainability, scalability, and operational viability.

The system should therefore be designed with sufficient modularity and documentation to support future development beyond the bachelor's thesis.

## 7.5 Stakeholder Summary

The relationship between the main stakeholders and the platform can be summarized as follows:

```mermaid
flowchart TD
    A[Intelligent Decision-Support System]

    B[Customers]
    C[Service Providers]
    D[Platform Administration]
    E[Project Author]
    F[Academic Supervisor and University]
    G[Future Platform Operators]

    B --> A
    C --> A
    D --> A
    E --> A
    F -. Academic evaluation .-> E
    G -. Future operation and maintenance .-> A
```

# 8. High-Level Product Workflow

The proposed platform is designed to support the complete service acquisition process, beginning when a customer identifies a service need and ending with service completion and post-service feedback.

Unlike a traditional service marketplace, where customers are primarily responsible for searching for providers and providers actively search for opportunities, the proposed Intelligent Decision-Support System actively supports the early stages of the process. The platform assists in understanding customer requirements, improving incomplete requests, identifying suitable providers, and initiating relevant service opportunities.

The high-level workflow is designed around the principle:

> **Understand the requirement first, then evaluate and recommend suitable providers.**

The system does not make the final hiring decision automatically. Instead, it improves the quality of information available to both parties, identifies suitable matches, and supports customers and providers in making informed decisions.

---

## 8.1 End-to-End Service Acquisition Workflow

The complete service acquisition process consists of several connected stages.

### Stage 1: Customer Identifies a Service Need

The workflow begins when a customer identifies a problem or service requirement.

The customer may not necessarily know:

- the exact technical terminology associated with the required service;
- which type of professional is required;
- what information a provider needs to prepare an accurate quotation; or
- which criteria should be considered when selecting a provider.

The platform should therefore allow the customer to begin the process by describing the requirement naturally rather than requiring them to immediately complete a complex structured form.

For example, a customer may initially describe a need as:

> "There is water leaking under my kitchen sink and I need someone to fix it as soon as possible."

At this stage, the request may contain enough information to identify the general service category, but additional details may still be required before meaningful provider recommendations can be generated.

---

### Stage 2: Customer Describes the Service Requirement

The customer provides an initial description of the required service using natural language.

Depending on the request, the customer may also provide available information such as:

- location;
- images;
- preferred deadline;
- urgency;
- available budget;
- preferred service date;
- other known requirements; and
- priorities relevant to provider selection.

The customer should not be required to know every necessary detail before starting the request.

The initial description represents the starting point for the Intelligent Decision-Support System rather than the final service specification.

---

### Stage 3: AI-Assisted Request Analysis

The system analyzes the information provided by the customer.

The purpose of this stage is to understand the request and identify information that may be relevant to the subsequent provider recommendation process.

Depending on the request, the analysis may identify:

- the likely service category;
- the general type of problem or required work;
- information explicitly provided by the customer;
- potentially missing information;
- ambiguous information;
- urgency;
- budget-related information;
- location-related information; and
- other request-specific characteristics.

The system should not attempt to make the provider recommendation immediately if important information required for meaningful matching is missing.

Instead, the platform proceeds to requirement refinement.

---

### Stage 4: Requirement Refinement and Clarification

If the system determines that the available information is insufficient, incomplete, or ambiguous, it asks the customer relevant clarification questions.

The clarification process should be adaptive rather than based on one fixed questionnaire for every service type.

For example, an urgent plumbing request may require questions about:

- the severity of the problem;
- whether the water supply can be stopped;
- the exact location of the property;
- whether emergency assistance is required; and
- when the provider can access the location.

A website development request may instead require questions about:

- the purpose of the website;
- expected functionality;
- required technologies or integrations;
- available budget;
- expected delivery timeline; and
- existing design or technical requirements.

The system should therefore ask for information that is relevant to the specific request.

The objective is not to collect every possible piece of information.

The objective is to collect **sufficient information to support meaningful provider evaluation while minimizing unnecessary customer effort**.

The refinement process may repeat until the system determines that the request contains sufficient information for the next stage.

---

### Stage 5: Structured Service Request Generation

Once sufficient information has been collected, the relevant information is converted into a structured service request.

This structured representation becomes the primary input for the provider recommendation process.

Depending on the service type, it may contain information such as:

- service category;
- service description;
- required skills;
- specific requirements;
- geographical location;
- service area requirements;
- urgency;
- preferred deadline;
- budget information;
- language requirements;
- customer priorities; and
- other service-specific attributes.

The purpose of structuring the request is to separate unstructured natural-language understanding from deterministic provider evaluation.

After this stage, the recommendation engine should not need to repeatedly reinterpret the complete customer description when structured information is already available.

---

### Stage 6: Provider Candidate Retrieval

The system retrieves a broad set of potentially relevant service providers.

Candidate retrieval should identify providers who may reasonably be considered for the specific request.

The initial candidate set may be based on broad compatibility factors such as:

- relevant service category;
- skills or areas of expertise;
- service area;
- geographical compatibility;
- availability; and
- other mandatory request characteristics.

This stage is intended to reduce the number of providers that need to be evaluated during detailed ranking.

The system does not yet determine which provider is the best match.

It identifies the group of providers that may potentially be suitable.

---

### Stage 7: Provider Eligibility Filtering

The retrieved candidates are evaluated against essential eligibility requirements.

Providers who do not satisfy mandatory conditions may be excluded before the ranking process begins.

Depending on the request, eligibility conditions may include:

- possession of required skills;
- compatibility with the requested service category;
- ability to provide the service in the required location or service area;
- current availability;
- language compatibility;
- completion of required provider profile information; and
- other mandatory request-specific requirements.

This stage is intentionally separate from ranking.

A provider who does not satisfy a mandatory requirement should not necessarily receive a lower ranking. In some situations, the provider should be excluded entirely.

For example, a highly experienced provider located outside the customer's required service area may not be eligible for a local emergency request.

This separation improves the clarity and explainability of the recommendation process.

---

### Stage 8: Provider Suitability Evaluation and Ranking

Providers who satisfy the essential eligibility requirements proceed to the detailed suitability evaluation stage.

The recommendation engine evaluates each eligible provider using multiple criteria relevant to the specific request.

Potential factors may include:

- skill compatibility;
- relevant professional experience;
- experience with similar services;
- portfolio relevance;
- geographical proximity;
- current availability;
- compatibility with the customer's budget;
- ratings and reputation information;
- verification status;
- supported languages; and
- customer-defined priorities.

The importance of these factors should not necessarily remain identical for every request.

For example:

- availability and proximity may be highly important for an urgent local repair;
- technical expertise and portfolio relevance may be more important for a software development project;
- price compatibility may become more important when the customer identifies cost as a primary priority.

The system should therefore evaluate suitability in the context of the specific request rather than relying on a universal definition of the best provider.

The output of this stage is a ranked list of eligible providers.

---

### Stage 9: Explainable Recommendation Generation

The highest-ranked providers are selected as recommendations.

However, the platform should not simply present an unexplained ranking.

For each recommended provider, the system should identify and communicate the primary factors that contributed to the recommendation.

For example:

> Recommended because of strong experience with similar projects, availability within the requested timeframe, and high compatibility with the customer's priority for quality.

The purpose of the explanation is to help the customer understand why a provider was considered suitable.

The explanation should communicate meaningful decision factors without necessarily exposing all internal calculations, scoring weights, or implementation details.

This stage supports:

- transparency;
- user trust;
- informed decision-making; and
- evaluation of the recommendation process.

---

### Stage 10: Provider Notification

A limited number of the highest-ranked and most suitable providers are notified about the service opportunity.

The exact number of providers may depend on future system rules and evaluation results. The platform is expected to recommend and notify a limited group rather than contacting every potentially eligible provider.

This approach is intended to:

- reduce unnecessary notifications;
- improve the relevance of opportunities received by providers;
- reduce customer effort;
- avoid requiring the customer to manually contact many providers; and
- create a more focused quotation process.

Receiving a notification does not obligate a provider to submit a quotation or accept the service.

It represents an opportunity identified by the Intelligent Decision-Support System as potentially relevant.

---

### Stage 11: Provider Reviews the Opportunity

A notified provider reviews the available service request information.

The provider may evaluate:

- the nature of the requested service;
- the scope of work;
- location or service area;
- required timeline;
- customer expectations;
- budget information where available; and
- any other relevant request details.

The provider then independently decides whether they are interested in the opportunity and able to perform the requested service.

The system does not automatically assign the provider to the customer.

---

### Stage 12: Provider Responds or Declines

A provider who is interested in the opportunity may submit a quotation.

The quotation process may include information such as:

- proposed price;
- estimated completion time;
- relevant conditions;
- additional notes; and
- other information required to communicate the proposed service arrangement.

Depending on the final product requirements, providers may also be allowed to edit their quotations within defined system rules.

Providers who are not interested or unavailable may decline the opportunity or choose not to respond.

The customer is therefore presented only with actual provider responses rather than being automatically assigned to a provider by the recommendation engine.

---

### Stage 13: Customer–Provider Communication

After a provider responds to the opportunity, communication may take place between the customer and the provider.

Communication may be used to:

- clarify remaining requirements;
- discuss the proposed quotation;
- answer service-related questions;
- confirm details before an agreement; and
- coordinate the service.

The communication stage recognises that even a well-refined service request may not eliminate the need for direct human discussion.

The Intelligent Decision-Support System improves the initial information and matching process but does not attempt to completely replace customer–provider interaction.

---

### Stage 14: Customer Reviews Quotations and Providers

The customer reviews the quotations received from responding providers.

At this stage, the customer may consider information such as:

- quotation price;
- estimated completion time;
- provider profile information;
- experience;
- portfolio evidence;
- ratings and reviews;
- recommendation explanations; and
- the customer's own communication with the provider.

The recommendation ranking serves as decision support.

It does not require the customer to select the highest-ranked provider or the provider with the lowest quotation.

The customer retains the final decision.

---

### Stage 15: Provider Selection and Service Agreement

Once the customer decides which provider to hire, the platform supports the creation or confirmation of a service agreement or contract.

Within the scope of this project, the contract primarily represents a structured record of the agreed service relationship.

It may contain information such as:

- selected customer;
- selected provider;
- agreed service;
- agreed quotation;
- relevant timeline;
- agreement status; and
- other relevant service details.

The platform is not intended to provide legal enforcement or financial protection mechanisms within the current project scope.

---

### Stage 16: Service Delivery

The selected provider performs the agreed service.

The exact operational process may vary significantly depending on the nature of the service.

For example:

- a plumber may perform the work at the customer's location;
- a software developer may complete the work remotely;
- a designer may submit digital deliverables; or
- another professional may provide services through a different delivery model.

The proposed system supports the service acquisition and agreement process but does not attempt to standardize how every service is physically or operationally delivered.

---

### Stage 17: Service Completion

Once the agreed service has been completed, the relevant service relationship or contract is marked as completed according to the rules defined by the system.

Service completion enables the post-service feedback process.

The detailed conditions for determining completion, handling disagreements, or resolving disputes are outside the scope of this high-level workflow and will be addressed separately if required.

---

### Stage 18: Post-Service Reviews

After service completion, both customers and service providers may submit reviews.

Reviews may support:

- reputation;
- trust;
- future provider evaluation;
- future recommendation processes; and
- feedback regarding the service relationship.

The detailed rules concerning review visibility, timing, anonymity, editing, moderation, and dispute handling will be defined later in the Product Requirements Document.

---

## 8.2 Complete High-Level Workflow Diagram

The overall workflow can be represented as follows:

```mermaid
flowchart TD
    A[Customer Identifies Service Need] --> B[Describe Service Requirement]
    B --> C[AI-Assisted Request Analysis]

    C --> D{Sufficient Information Available?}

    D -->|No| E[Ask Relevant Clarification Questions]
    E --> F[Customer Provides Additional Information]
    F --> C

    D -->|Yes| G[Generate Structured Service Request]

    G --> H[Retrieve Provider Candidates]
    H --> I[Filter Ineligible Providers]
    I --> J[Evaluate Provider Suitability]
    J --> K[Rank Eligible Providers]
    K --> L[Generate Explainable Recommendations]

    L --> M[Notify Selected Providers]
    M --> N{Provider Interested and Available?}

    N -->|Yes| O[Submit Quotation]
    N -->|No| P[Decline or Ignore Opportunity]

    O --> Q[Customer Reviews Quotations and Providers]

    P --> R{Sufficient Provider Responses?}
    R -->|No| H
    R -->|Yes| Q

    Q --> S[Customer Selects Provider]
    S --> T[Create or Confirm Service Agreement]
    T --> U[Service Delivery]
    U --> V[Service Completion]
    V --> W[Post-Service Reviews]
```

## 8.3 AI-Assisted Requirement Refinement Workflow

Requirement refinement represents one of the central decision-support processes within the platform.

The customer begins by explaining the service need in their own words.

The system then follows a continuous refinement process:

1. Analyze the available information.
2. Extract information relevant to the service request.
3. Identify potentially missing or ambiguous information.
4. Determine whether the missing information is important for provider evaluation.
5. Ask relevant clarification questions.
6. Incorporate the customer's responses into the request.
7. Reassess the completeness of the request.
8. Continue until sufficient information is available.

This can be represented as:

```mermaid
flowchart TD
    A[Customer Provides Initial Description] --> B[Analyze Available Information]
    B --> C[Extract Relevant Request Attributes]
    C --> D[Identify Missing or Ambiguous Information]
    D --> E{Important Information Missing?}

    E -->|Yes| F[Generate Relevant Clarification Questions]
    F --> G[Customer Provides Response]
    G --> H[Update Request Information]
    H --> B

    E -->|No| I[Finalize Structured Service Request]
```

The system should avoid asking questions simply because information could theoretically be collected.

A clarification question should be asked when the answer is expected to meaningfully improve:

- understanding of the requested service;
- eligibility filtering;
- provider evaluation;
- recommendation quality; or
- the provider's ability to prepare an informed quotation.

## 8.4 Provider Recommendation Workflow

Once a sufficiently refined service request is available, the provider recommendation process begins.

The recommendation process is designed as a multi-stage pipeline.

### Stage 1: Candidate Retrieval

A broad group of potentially relevant providers is retrieved.

The purpose is to identify providers who may reasonably match the service request.

---

### Stage 2: Eligibility Filtering

Mandatory requirements are applied.

Providers who cannot satisfy essential conditions are excluded.

This stage answers:

> Can this provider reasonably perform this service under the customer's required conditions?

---

### Stage 3: Suitability Evaluation

Eligible providers are evaluated using relevant measurable criteria.

This stage answers:

> How suitable is this provider for this specific request?

---

### Stage 4: Context-Aware Ranking

The evaluated providers are ranked.

The relative importance of different factors may depend on:

- the service type;
- urgency;
- location dependence;
- request characteristics; and
- customer priorities.

---

### Stage 5: Recommendation Selection

A limited number of the highest-ranked providers are selected.

The selected group becomes the initial set of providers notified about the opportunity.

---

### Stage 6: Recommendation Explanation

The main factors contributing to each recommendation are identified and converted into understandable explanations for the customer.

The recommendation process can therefore be summarized as:
> Structured Service Request > Candidate Retrieval > Eligibility Filtering > Suitability Evaluation > Context-Aware Ranking > Top Provider Selection > Explainable Recommendations > Provider Notification

The exact scoring methodology, weighting system, normalization methods, and ranking algorithms are intentionally outside the scope of this document.

These will be defined and evaluated separately as part of the Recommendation Engine Specification.

---

## 8.5 Provider Participation Workflow

A provider recommendation does not represent an automatic assignment.

The platform identifies potentially suitable providers and gives them the opportunity to respond.

The provider workflow is:
```mermaid
flowchart TD
    A[Provider Receives Opportunity Notification] --> B[Review Service Request]
    B --> C{Interested and Able to Perform the Service?}

    C -->|No| D[Decline or Ignore Opportunity]
    C -->|Yes| E[Prepare Quotation]
    E --> F[Submit Quotation]

    F --> G[Communicate with Customer if Required]
    G --> H{Customer Selects Provider?}

    H -->|Yes| I[Confirm Service Agreement]
    H -->|No| J[Opportunity Closed]
```

This workflow preserves provider autonomy.

The system may determine that a provider is highly suitable, but the provider remains responsible for deciding whether to participate.

Similarly, receiving multiple quotations does not obligate the customer to select a particular provider.

## 8.6 Customer Decision-Making Workflow

The customer remains the final decision-maker throughout the provider selection process.

After receiving quotations, the customer can consider:

- the platform's provider recommendations;
- recommendation explanations;
- provider experience;
- portfolio information;
- ratings and reviews;
- quotation price;
- proposed completion time;
- communication with the provider; and
- personal preferences.

The final selection process can therefore be represented as:
> Provider Recommendations + Provider Profiles + Recommendation Explanations + Provider Quotations + Customer–Provider Communication + Customer Preferences > Informed Customer Decision

The purpose of the Intelligent Decision-Support System is to improve the quality of the customer's decision, not to remove the customer from the decision-making process.

## 8.7 Decision-Making Responsibilities

The platform distributes responsibilities between the customer, the Intelligent Decision-Support System, and service providers.

| Decision or Activity                          | Primary Responsibility              |
| --------------------------------------------- | ----------------------------------- |
| Describing the service need                   | Customer                            |
| Providing service-related information         | Customer                            |
| Identifying potentially missing information   | Intelligent Decision-Support System |
| Providing clarification                       | Customer                            |
| Structuring the service request               | Intelligent Decision-Support System |
| Retrieving provider candidates                | Recommendation Engine               |
| Applying eligibility requirements             | Recommendation Engine               |
| Evaluating provider suitability               | Recommendation Engine               |
| Ranking providers                             | Recommendation Engine               |
| Explaining recommendation factors             | Intelligent Decision-Support System |
| Deciding whether to respond to an opportunity | Service Provider                    |
| Preparing and submitting a quotation          | Service Provider                    |
| Selecting the final provider                  | Customer                            |
| Delivering the service                        | Service Provider                    |
| Confirming or recording the service agreement | Customer and Service Provider       |
| Completing the service relationship           | Customer and Service Provider       |
| Providing post-service feedback               | Customer and Service Provider       |

This distribution reflects the fundamental philosophy of the proposed platform:

> #### The system supports decisions by improving information and evaluating measurable suitability, while customers and service providers retain control over their own consequential decisions.

## 8.8 Core Workflow Principles

The high-level workflow is guided by the following principles:

1. Customers should be able to begin with a natural-language description of their need.
2. The system should improve information quality before provider ranking begins.
3. Clarification should be relevant and adaptive rather than based on a universal questionnaire.
4. AI-assisted understanding and deterministic provider evaluation should remain conceptually separate.
5. Mandatory eligibility requirements should be applied before detailed provider ranking.
6. Provider suitability should be evaluated in the context of the specific request.
7. Customer priorities may influence the recommendation process.
8. Recommendations should include understandable explanations.
9. Only a limited group of suitable providers should initially receive an opportunity notification.
10. Providers retain the right to decide whether to participate.
11. Customers retain the final decision regarding whom to hire.
12. The platform supports the decision-making process without guaranteeing service outcomes.

These principles define the intended behaviour of the overall product workflow and provide the foundation for more detailed functional requirements in subsequent documents.

# 9. Product Differentiators and Innovation

The proposed Intelligent Decision-Support System differs from a conventional service marketplace by taking a more active role in the service discovery and provider selection process.

Rather than requiring customers to independently search through provider profiles and determine which providers may be suitable, the system assists in understanding the customer's requirements, refining incomplete requests, evaluating provider suitability, and recommending a limited group of relevant providers.

The primary differentiation of the proposed system lies not in claiming that individual technologies or features are entirely new, but in the way they are integrated into a unified service-acquisition workflow.

## 9.1 Key Product Differentiators

The main characteristics that distinguish the proposed system from a conventional service marketplace are:

- **AI-assisted requirement refinement:** Customers can initially describe their needs naturally, while the system identifies relevant missing or ambiguous information and asks clarification questions where necessary.

- **Proactive provider discovery:** Instead of requiring customers to manually search for providers, the system identifies suitable candidates and notifies a limited group of relevant service providers.

- **Context-aware provider evaluation:** Providers are evaluated according to the specific requirements of each service request rather than through a single universal definition of the best provider.

- **Customer-priority-aware recommendations:** Relevant customer priorities, such as quality, speed, cost, or proximity, can influence the provider evaluation process.

- **Explainable recommendations:** The system communicates the main factors contributing to a provider's recommendation, helping customers understand why a provider was considered suitable.

- **Selective use of AI:** AI-assisted processing is primarily used for understanding and refining unstructured customer input, while structured provider evaluation and ranking can use deterministic and measurable logic where appropriate.

## 9.2 Innovation of the Proposed Approach

The proposed system does not claim that online marketplaces, Artificial Intelligence, recommendation systems, or provider ratings are individually novel concepts.

The primary innovation lies in combining these elements into a single Intelligent Decision-Support workflow:

```text
Customer describes a need
        ↓
AI-assisted requirement understanding
        ↓
Adaptive request refinement
        ↓
Structured service request
        ↓
Provider filtering and evaluation
        ↓
Context-aware ranking
        ↓
Explainable recommendations
        ↓
Selected providers are notified
        ↓
Customer receives quotations and makes the final decision
```

This approach shifts the platform from a primarily passive marketplace, where users are largely responsible for finding and evaluating each other, towards a system that actively supports both requirement understanding and provider selection.

## 9.3 Summary

The proposed system is differentiated by its combination of AI-assisted requirement refinement, context-aware provider evaluation, proactive provider notification, customer-priority-aware ranking, and explainable recommendations.

The central contribution of the proposed approach is therefore the integration of these components into a unified Intelligent Decision-Support System that assists users throughout the service discovery and provider selection process while preserving customer and provider autonomy.

A detailed comparison with existing platforms, recommendation systems, and related academic research will be conducted separately during the literature review and evaluation stages of the thesis.

# 10. Assumptions and Risks

The proposed Intelligent Decision-Support System is based on several assumptions regarding user behaviour, data quality, provider availability, and technical operation. The project also involves practical and technical risks that may affect the implementation and evaluation of the system.

Identifying these assumptions and risks is important because the quality of the proposed system depends not only on the recommendation algorithm but also on the quality of the information available to it and the behaviour of users interacting with the platform.

## 10.1 Key Assumptions

The project is based on the following assumptions:

- Customers provide reasonably accurate information about their service requirements and respond to relevant clarification questions when necessary.

- Service providers maintain sufficiently complete and accurate profiles, including information relevant to matching, such as skills, location, service areas, availability, and other required profile information.

- A sufficient number of relevant service providers are available within the system to make meaningful provider recommendations possible.

- Service providers respond to relevant service opportunities within a reasonable period.

- The structured information extracted or refined from customer requests is sufficiently accurate to support provider filtering and evaluation.

- Customers and service providers retain responsibility for their final decisions and interactions, while the system acts as a decision-support mechanism rather than an autonomous decision-maker.

- The selected AI model or language-processing approach is capable of supporting the required level of request understanding and clarification within the technical constraints of the project.

- Deterministic evaluation criteria can be defined for a significant part of the provider recommendation process.

These assumptions will influence both the implementation and evaluation of the proposed system.

## 10.2 Key Risks and Limitations

Several risks may affect the quality, reliability, or evaluation of the proposed system.

### Limited or Incomplete Data

New providers may have limited experience, ratings, reviews, or portfolio information within the platform. Similarly, some customers may provide incomplete service descriptions.

Limited data may reduce the amount of information available for provider evaluation and create challenges when comparing new and established providers.

### Cold-Start Problem

The system may initially contain too few providers, too little historical interaction data, or insufficient reviews to support certain evaluation criteria.

This may particularly affect the ability to evaluate reputation-related factors and test the recommendation system using realistic data.

### Incorrect AI Interpretation

AI-assisted analysis may incorrectly interpret a customer's description, misunderstand the intended service, identify irrelevant missing information, or fail to identify important details.

The system should therefore treat AI-generated interpretations as part of an assisted refinement process rather than allowing an AI model to make final hiring decisions independently.

### Recommendation Bias

Provider recommendations may become biased if certain factors, such as ratings or historical activity, disproportionately benefit established providers.

Similarly, incomplete or inaccurate provider data may affect rankings in ways that do not accurately represent actual provider suitability.

The recommendation design and evaluation should therefore consider fairness and the treatment of providers with limited historical data.

### Limited Local Model Performance

The planned implementation may rely on locally hosted language models and resource-constrained hardware.

Smaller or locally deployed models may provide lower-quality language understanding than larger commercial AI systems, particularly when handling complex, ambiguous, or highly specialized requests.

This limitation must be considered when designing the requirement-refinement process.

### Provider Non-Response

A highly ranked provider may choose not to respond to a service opportunity.

If too few recommended providers submit quotations, the system may need to consider additional recommendation or notification strategies.

The exact handling of such scenarios will be defined during later product and technical design stages.

### Data Quality and User Behaviour

The system cannot guarantee that customers or providers provide truthful, complete, or up-to-date information.

Inaccurate profile information, outdated availability, misleading portfolio content, or incomplete service requests may negatively affect recommendation quality.

### Evaluation Limitations

As the system is developed as part of a bachelor's thesis, evaluation may be limited by:

- available development time;
- computational resources;
- access to realistic datasets;
- the number of available test participants; and
- the size of the implemented prototype.

The evaluation should therefore clearly distinguish between the demonstrated performance of the prototype and broader claims about large-scale real-world performance.

## 10.3 Risk Mitigation Approach

The project will attempt to reduce the identified risks through several design principles:

- requiring essential provider profile information before providers become eligible for recommendations;
- refining incomplete customer requests before provider evaluation begins;
- separating AI-assisted language understanding from deterministic provider evaluation where practical;
- limiting AI responsibility for consequential decisions;
- providing explainable recommendation factors;
- evaluating the recommendation pipeline using defined and reproducible criteria;
- considering new-provider and limited-data scenarios during evaluation; and
- documenting the limitations of the prototype and evaluation methodology.

Not all risks can be completely eliminated within the scope of the project. However, identifying them during the project definition stage provides a clearer foundation for later design, implementation, and evaluation decisions.


# 11. Success Criteria

The success of the proposed Intelligent Decision-Support System will be evaluated across product, technical, and research dimensions.

The project should not be considered successful merely because the platform has been implemented and the individual features function independently. The central objective is to demonstrate that the proposed workflow can support customers in describing service requirements, improve the quality of information used for provider matching, and generate meaningful and explainable provider recommendations.

The following criteria define the conditions against which the implemented prototype and its evaluation will be assessed.

## 11.1 Product Success Criteria

From a product perspective, the system will be considered successful if the core service-acquisition workflow can be completed from the initial customer request to provider selection.

The system should enable customers to:

- describe a service need using natural language;
- provide additional information when clarification is required;
- receive a sufficiently structured service request;
- receive relevant provider recommendations;
- understand the main reasons behind provider recommendations;
- receive and review provider quotations; and
- make the final provider selection.

The system should also enable service providers to:

- create and maintain sufficiently complete profiles;
- receive relevant service opportunities;
- review service requests;
- decide whether to participate;
- submit quotations; and
- communicate with customers when required.

The complete workflow should demonstrate that the platform can support the intended interaction between customers and service providers without requiring either party to rely primarily on manual marketplace searching.

## 11.2 Technical Success Criteria

From a technical perspective, the project will be considered successful if the core components of the Intelligent Decision-Support System operate as an integrated system.

The implementation should demonstrate:

- successful analysis of customer service descriptions;
- identification of relevant information for the service request;
- support for clarification and request refinement;
- generation of a structured representation of the request;
- retrieval of potentially suitable providers;
- filtering of providers based on mandatory eligibility requirements;
- evaluation of eligible providers using defined criteria;
- generation of a ranked provider list;
- consideration of relevant customer priorities;
- generation of understandable recommendation explanations; and
- proactive notification of selected providers.

The recommendation process should also be sufficiently modular to allow its individual stages to be tested and evaluated independently.

Where deterministic logic is used, the system should produce consistent and reproducible results when the same input data and evaluation rules are applied.

The technical implementation should operate within the practical computational and resource limitations available for the project.

## 11.3 Recommendation Quality Criteria

Because provider recommendation represents the central decision-support component of the project, its quality should be evaluated separately.

The evaluation should examine whether the recommendation process:

- successfully excludes providers who do not satisfy mandatory requirements;
- ranks providers according to the defined suitability criteria;
- responds appropriately when customer priorities or request characteristics change;
- produces recommendations that can be justified using identifiable evaluation factors;
- does not depend exclusively on general provider popularity;
- can reasonably evaluate providers with different levels of historical platform data; and
- produces results that are consistent with the intended recommendation logic.

Recommendation quality should not be evaluated only by whether the highest-ranked provider is considered objectively perfect.

Provider suitability can involve subjective factors, and the final hiring decision remains the responsibility of the customer.

The evaluation should therefore focus on whether the recommendation process behaves consistently, meaningfully, and according to the defined evaluation criteria.

## 11.4 Explainability Success Criteria

The explainability component will be considered successful if the system can communicate the main reasons behind provider recommendations in a way that is understandable to users.

Recommendation explanations should:

- reflect the actual factors used in provider evaluation;
- identify meaningful strengths or compatibility factors;
- remain consistent with the resulting recommendation;
- avoid unsupported or misleading claims; and
- provide information relevant to the customer's hiring decision.

The objective is not to expose every internal score or technical calculation.

Instead, the system should provide sufficient information for a user to understand why a provider was considered suitable for the specific request.

## 11.5 Research Success Criteria

From a research perspective, the project will be considered successful if the proposed approach can be systematically designed, implemented, and evaluated.

The thesis should demonstrate:

- a clearly defined service-discovery and provider-selection problem;
- a justified Intelligent Decision-Support approach;
- a documented method for AI-assisted requirement refinement;
- a defined provider recommendation and ranking methodology;
- an explanation of how relevant provider evaluation criteria are selected;
- an evaluation methodology for the implemented prototype;
- analysis of the obtained results;
- identification of the limitations of the proposed approach; and
- discussion of possible improvements and future work.

The project should also distinguish between:

- what was successfully demonstrated by the prototype;
- what remains limited by available data, computational resources, or evaluation conditions; and
- what would require further research or large-scale real-world testing.

## 11.6 Overall Success of the Project

The overall project will be considered successful if the implemented prototype demonstrates the complete intended concept of the proposed Intelligent Decision-Support System.

This includes demonstrating the following end-to-end process:

```text
Customer describes a service need
        ↓
System analyzes the request
        ↓
Relevant missing information is identified
        ↓
Customer provides clarification where necessary
        ↓
A structured service request is generated
        ↓
Potential providers are retrieved and filtered
        ↓
Eligible providers are evaluated and ranked
        ↓
Explainable recommendations are generated
        ↓
Selected providers receive the service opportunity
        ↓
Interested providers submit quotations
        ↓
Customer reviews the available options
        ↓
Customer makes the final provider selection
```


# 12. Conclusion

This Project Definition presents the proposed development of an Intelligent Decision-Support System designed to improve the process of service discovery and provider selection.

The project addresses the limitations of traditional service marketplaces, where customers are often required to independently formulate complete service requests, search through large numbers of provider profiles, compare available options, and determine which provider is most suitable. At the same time, service providers may need to continuously search for relevant opportunities and compete for visibility without considering their actual suitability for a particular request.

The proposed system introduces a more active approach to the service-acquisition process.

Customers begin by describing their service needs using natural language. The system assists in understanding the request, identifying relevant missing information, and refining the request before provider recommendation begins. Once sufficient information is available, the system evaluates potentially suitable providers through a structured recommendation process that considers relevant eligibility requirements, provider characteristics, request context, and customer priorities.

Rather than requiring customers to manually discover and contact large numbers of providers, the system identifies a limited group of suitable candidates and proactively delivers relevant service opportunities to them. Providers retain the freedom to decide whether to respond, while customers retain complete control over the final provider selection.

The proposed approach combines AI-assisted requirement understanding with structured and deterministic provider evaluation where appropriate. This separation is intended to make efficient use of AI capabilities while supporting reproducibility, explainability, and systematic evaluation of the recommendation process.

The central contribution of the proposed system lies in the integration of:

- natural-language service request understanding;
- adaptive requirement refinement;
- structured request generation;
- multi-stage provider filtering and evaluation;
- context-aware provider ranking;
- customer-priority-aware recommendations;
- explainable recommendation reasoning; and
- proactive provider opportunity notification.

The system is not intended to replace human decision-making or guarantee the outcome of a service relationship. Instead, it acts as a decision-support mechanism that aims to improve information quality, reduce unnecessary search effort, and assist both customers and service providers in identifying more relevant opportunities.

The scope of the project is intentionally focused on the core service discovery, requirement refinement, and provider recommendation workflow. Features such as integrated payment processing, advanced legal enforcement, large-scale moderation, and commercial monetization are outside the scope of the current implementation.

The project will ultimately be evaluated not only on the successful implementation of individual platform features, but on whether the complete proposed workflow can function as an integrated system. Particular attention will be given to the effectiveness of requirement refinement, provider filtering and ranking, recommendation explainability, and the practical feasibility of the proposed approach within the constraints of a bachelor's thesis.

This Project Definition establishes the conceptual foundation and boundaries of the proposed system. The next stages of the project will translate this definition into more detailed product requirements, system architecture, recommendation methodology, implementation decisions, and research evaluation procedures.

The document therefore serves as the starting point for the subsequent design and development of the proposed Intelligent Decision-Support System.