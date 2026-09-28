# Intelligent Service Request and Provider Recommendation Platform

## Product Requirements Document (PRD)

**Version:** 1.0


**Status:** 


**Author:** Bhavik Parmar



---

# 1. PRD Overview

## 1.1 Purpose

This Product Requirements Document (PRD) defines the functional requirements and expected behaviour of the service marketplace platform described in the Project Definition.

The Project Definition establishes the overall problem, vision, objectives, and scope of the project. This PRD builds on that foundation by defining how the platform is expected to function.

---

## 1.2 Document Scope

This PRD focuses on the functional requirements of the platform, including:

- user roles and profile management;
- service request creation and AI-assisted requirement refinement;
- provider retrieval, eligibility, suitability evaluation, and recommendations;
- provider quotations and customer selection;
- service progress, completion, and reviews; and
- notifications, cancellation, and other supporting workflows.

Technical implementation details and detailed algorithm design are outside the scope of this document unless required to define expected product behaviour.

---

## 1.3 Prototype Context

The platform is being developed as an academic prototype with a primary focus on the provider matching and recommendation process.

Accordingly, some real-world marketplace functionality is intentionally simplified or excluded. Detailed scope limitations and future enhancements are defined where relevant throughout this PRD.

# 2. Product Context and Approach

## 2.1 Product Context

The platform is a service marketplace that connects customers with suitable service providers. Its primary focus is to improve provider discovery by using structured service requirements and provider information to identify and recommend suitable matches.

The platform supports both Remote and In-Person services.

---

## 2.2 Product Approach

Instead of requiring customers to manually search through providers, the platform shall guide them through creating and refining a service request.

The structured request shall then be used to retrieve eligible providers, evaluate their suitability, and generate ranked recommendations based on the specific requirements and customer priorities.

The customer shall retain control over the final provider selection.

---

## 2.3 Key Product Principle

The platform shall distinguish between whether a provider is **eligible** to provide a service and how **suitable** the provider is for a specific request.

Eligibility shall determine whether a provider meets the mandatory requirements of a request. Suitability shall determine how well eligible providers match the customer's specific requirements and priorities.

This distinction shall form the basis of the provider matching and recommendation process.

# 3. Product Goals and Boundaries

## 3.1 Product Goals

The platform shall focus on improving the process of matching customers with suitable service providers.

Its primary goals are to:

- collect and structure service requirements before provider evaluation;
- identify providers who meet the mandatory requirements of a service request;
- evaluate and rank eligible providers based on their relevance to the specific request;
- consider customer priorities during provider ranking;
- provide clear provider recommendations while allowing customers to make the final selection;
- support both Remote and In-Person services; and
- provide a simplified end-to-end workflow from service request creation to service completion and reviews.

---

## 3.2 Product Boundaries

The current project is an academic prototype and does not aim to implement every feature of a real-world service marketplace.

The primary focus is the provider matching and recommendation process. Features that are not required to demonstrate the core workflow, such as payment processing, legally binding contracts, dispute resolution, negotiation, and other advanced marketplace functionality, are outside the scope of the current prototype unless specifically defined in later sections of this PRD.

Future enhancements may extend the platform beyond the functionality defined in this document.

# 4. User Roles

## 4.1 Overview

The platform shall support two primary user roles:

- Customer; and
- Service Provider.

A user shall select their role during registration, and each account shall have only one role in the current prototype.

---

## 4.2 Customer

Customers use the platform to create service requests and find suitable service providers.

Customers shall be able to:

- manage their profile information;
- create and manage service requests;
- provide service requirements and priorities;
- review provider recommendations and quotations;
- select a provider;
- confirm service completion; and
- review completed services and providers.

---

## 4.3 Service Provider

Service providers use the platform to present their professional information and respond to relevant service opportunities.

Service providers shall be able to:

- manage their professional profile, skills, experience, availability, and service preferences;
- receive relevant service opportunities;
- review service requests and submit quotations;
- mark assigned services as completed; and
- review customers after service completion.

# 5. Core Concepts and Definitions

## 5.1 Overview

This section defines the core concepts used throughout the platform. Detailed functional behaviour and requirements for these concepts are defined in the relevant sections of this PRD.

---

## 5.2 Service Request

A Service Request represents a customer's requirement for a specific service. It contains the information required to understand the requested service and support provider matching.

Service requests may be created for either Remote or In-Person services.

---

## 5.3 Service Provider

A Service Provider is a user who offers one or more services through the platform.

Provider information, including skills, professional experience, availability, location or service area, and service preferences, may be used during provider evaluation and recommendation.

---

## 5.4 Structured Service Requirements

Structured Service Requirements represent the refined and organised information extracted or collected from a customer's service request.

This information is used to identify relevant providers and evaluate their suitability for the specific request.

---

## 5.5 Eligibility and Suitability

**Eligibility** determines whether a provider satisfies the mandatory requirements required to participate in a service request.

**Suitability** determines how well an eligible provider matches the specific requirements and priorities of the customer.

A provider must be eligible before being considered in the suitability ranking.

---

## 5.6 Provider Recommendation

A Provider Recommendation is a provider presented to the customer based on the platform's provider evaluation and ranking process.

Recommendations support the customer's decision-making but do not automatically determine the final provider selection.

---

## 5.7 Quotation

A Quotation is an offer submitted by a provider in response to a service opportunity.

It contains the provider's proposed price and other relevant information required for the customer to evaluate the offer.

---

## 5.8 Service Lifecycle

The Service Lifecycle represents the progression of a service from request creation through provider matching, provider selection, service completion, and review.

Detailed request and service statuses are defined in the relevant lifecycle and workflow sections of this PRD.

# 6. Service-Acquisition Lifecycle and State Model

## 6.1 Overview

This section defines the primary lifecycle of a service request from its creation to completion and review.

The lifecycle establishes:

- the main stages through which a service request progresses;
- the actions that move the request between stages;
- the roles responsible for those actions; and
- the main alternative paths, including cancellation and provider non-response.

The state model is intentionally simplified for the academic prototype. Advanced functionality such as request editing after submission, automated expiry, automatic recovery when providers do not respond, and post-agreement cancellation is outside the current scope.

## 6.2 Primary Service Request Lifecycle

The primary lifecycle is:

```text
Draft
  ↓
Under Refinement
  ↓
Ready for Provider Evaluation
  ↓
Provider Evaluation
  ↓
Provider Recommendations Generated
  ↓
Top 5 Providers Notified
  ↓
Awaiting Provider Responses
  ↓
Quotations Available
  ↓
Provider Selected
  ↓
Agreement Created / Service In Progress
  ↓
Awaiting Completion Confirmation
  ↓
Completed
  ↓
Reviews
```

A request may remain in the provider-response stage until the customer selects a provider or cancels the request.

## 6.3 Request Creation and Draft

A customer begins by creating a service request and providing an initial description of the required service.

An unfinished request may be saved as a Draft.

For the academic prototype:

- draft information is stored in the browser's local storage;
- the customer can return and continue the request later;
- the customer can delete the draft and start a new request;
- deleting a draft permanently removes the stored draft information; and
- draft information may be lost if the browser's local storage is cleared.

A draft does not enter provider evaluation and is not visible to service providers.

## 6.4 Requirement Refinement

Once the customer begins the refinement process, the request enters the Under Refinement stage.

The platform analyses the available request information and asks relevant clarification questions when required.

The customer cannot proceed to provider evaluation while required information for the specific request is incomplete.

If the customer leaves before refinement is completed, the current progress remains stored locally and can be continued later.

The request becomes Ready for Provider Evaluation only when all required information has been collected.


## 6.5 Provider Evaluation and Recommendations

When a request is ready, the platform performs the provider evaluation process.

The process includes:

1. retrieving potentially relevant provider candidates;
2. applying mandatory eligibility requirements;
3. evaluating the suitability of eligible providers;
4. ranking suitable providers; and
5. generating recommendation information and explanations.

The resulting providers are available to the customer as ranked recommendations.

The customer cannot edit the request after it enters the provider evaluation process in the current prototype.

## 6.6 Provider Notification

After provider recommendations are generated, the top 5 suitable providers are automatically notified about the service opportunity.

The customer can also view the broader ranked recommendation list and may manually select additional recommended providers to receive the opportunity.

A provider may receive only one active opportunity for the same service request.

Automatically notifying the top 5 providers does not mean that the customer must select one of them. Final provider selection remains under customer control.

## 6.7 Provider Responses and Quotations

A notified provider may:

- decline the service opportunity;
- submit a quotation; or
- take no action.

There is no separate Interested state. Submitting a quotation represents the provider's willingness to participate.

For the current prototype:

- submitted quotations cannot be edited;
- submitted quotations cannot be withdrawn; and
- the customer cannot explicitly reject an individual quotation.

The customer can review all available quotations and provider information before making a final selection.

If some or all providers decline or do not respond, the request remains active in the system indefinitely.

The customer may still manually select additional providers from the broader recommendation list.


## 6.9 Service Completion

When the service is finished, the provider marks it as completed.

The request then enters Awaiting Completion Confirmation.

The customer must confirm completion before the service is marked as Completed.

The simplified completion flow is:
```text
Service In Progress
        ↓
Provider Marks Completed
        ↓
Awaiting Customer Confirmation
        ↓
Completed
```

If the customer does not confirm completion, the request remains in the Awaiting Completion Confirmation stage.

Advanced dispute handling is outside the scope of the current prototype.


## 6.10 Reviews

After a service is marked as Completed, both the customer and the selected provider become eligible to review each other.

The review process is intentionally simple for the current prototype.

The platform does not implement:

- double-blind review release;
- advanced review moderation; or
- complex review-dispute handling.


## 6.11 Request Cancellation

The customer may cancel a service request at any time before a provider is selected and the Service Agreement is created.

Cancellation may occur during:

- Draft;
- Under Refinement;
- Ready for Provider Evaluation;
- Provider Evaluation;
- Provider Recommendation and Response stages; or
- while quotations are available.

When a request is cancelled:

- it stops progressing through the active service-acquisition workflow;
- active provider opportunities are closed; and
- no further provider selection can occur.

Post-agreement cancellation is outside the scope of the current prototype.

## 6.12 Simplified State Summary

| State                              | Description                                                     | Primary Trigger            |
| ---------------------------------- | --------------------------------------------------------------- | -------------------------- |
| Draft                              | Unfinished request stored locally                               | Customer starts a request  |
| Under Refinement                   | Required request information is being collected                 | Customer begins refinement |
| Ready for Provider Evaluation      | Required information has been collected                         | Refinement is completed    |
| Provider Evaluation                | Providers are retrieved, filtered, and evaluated                | System starts evaluation   |
| Provider Recommendations Generated | Ranked providers and explanations are available                 | Evaluation is completed    |
| Awaiting Provider Responses        | Top 5 and any additional selected providers can respond         | Providers are notified     |
| Quotations Available               | One or more providers have submitted quotations                 | Provider submits quotation |
| Service In Progress                | A provider has been selected and an agreement record is created | Customer selects provider  |
| Awaiting Completion Confirmation   | Provider has marked the service as completed                    | Provider marks completed   |
| Completed                          | Customer confirms completion                                    | Customer confirms          |
| Cancelled                          | Request is cancelled before agreement creation                  | Customer cancels           |


## 6.13 Key Lifecycle Rules

The following rules apply throughout the lifecycle:

1. A request cannot proceed to provider evaluation with incomplete required information.
2. Draft and incomplete refinement progress may be stored only in browser local storage for the current prototype.
3. Request editing after provider evaluation is outside the current scope.
4. The top 5 suitable providers are automatically notified.
5. The customer may manually notify additional providers from the broader recommendation list.
6. A provider may have only one active opportunity for the same request.
7. Providers are not required to accept an opportunity.
8. Submitting a quotation represents provider participation.
9. Quotations cannot be edited, withdrawn, or individually rejected in the current prototype.
10. The request remains active if providers decline or do not respond.
11. The customer may select only one provider for a request.
12. Selecting a provider automatically creates the simplified Service Agreement and moves the service to In Progress.
13. Selecting one provider closes the opportunity for all other providers.
14. The provider marks the service as completed, and the customer confirms completion.
15. Both participants may review each other after completion.
16. The customer may cancel the request at any time before an agreement is created.
17. Post-agreement cancellation and advanced dispute handling are outside the current scope.

# 7. Functional Requirements

## 7.1 Overview

This section defines the functional requirements of the Intelligent Service Request and Provider Recommendation Platform.

The requirements describe the functionality the system must provide to support the product goals, user roles, core concepts, and service-acquisition lifecycle defined in the previous sections.

The functional requirements are organized into feature areas. Each feature area will define the required system behaviour, relevant user actions, validation rules, and applicable constraints.

The requirements in this section focus on the functionality necessary for the academic prototype. Advanced commercial marketplace functionality and features outside the established project scope are excluded.

---

## 7.2 Requirement Structure

Each functional requirement should be defined using a unique identifier and a clear statement of required system behaviour.

The following format should be used:

| Field | Description |
| --- | --- |
| Requirement ID | Unique identifier for the requirement |
| Requirement | Clear description of what the system must support or perform |
| Actor | User role or system responsible for the action |
| Priority | Importance of the requirement within the prototype |
| Acceptance Criteria | Conditions used to determine whether the requirement has been successfully implemented |

Where necessary, additional business rules, validation requirements, or edge cases may be defined alongside the relevant requirement.

Requirements should describe expected product behaviour rather than prescribing unnecessary technical implementation details.

---

## 7.3 Requirement Priority Levels

The following priority levels are used throughout this section:

### Must Have

A requirement that is necessary for the core academic prototype and primary product workflow.

Without the requirement, a major part of the intended service-acquisition process cannot function as defined.

### Should Have

A requirement that provides meaningful value to the product but is not essential to demonstrating the minimum end-to-end workflow.

### Could Have

A requirement that would improve the product or user experience but may be implemented only if time and project constraints allow.

### Out of Scope

A capability intentionally excluded from the current prototype.

Out-of-scope functionality may be considered for future development but is not treated as a current implementation requirement.

---

## 7.4 Functional Requirement Areas

The functional requirements are organized into the following feature areas:

### 7.4.1 Authentication and Account Management

Defines requirements related to:

- user registration;
- authentication;
- account access;
- role selection;
- email verification where applicable; and
- basic account management.

---

### 7.4.2 Customer Profile Management

Defines requirements related to:

- creating and maintaining customer profile information;
- managing relevant account details; and
- accessing customer-related service activity.

---

### 7.4.3 Service Provider Profile Management

Defines requirements related to:

- creating and maintaining professional provider profiles;
- managing skills, expertise, experience, and other relevant information;
- managing portfolio information;
- defining service areas, availability, and other applicable details; and
- maintaining information used by the provider evaluation process.

---

### 7.4.4 Service Request Creation and Management

Defines requirements related to:

- starting a service request;
- providing an initial natural-language description;
- saving and deleting local drafts;
- providing additional request information;
- storing request information;
- managing requests according to their lifecycle; and
- cancelling requests before agreement creation.

---

### 7.4.5 AI-Assisted Requirement Refinement

Defines requirements related to:

- analysing initial service descriptions;
- identifying relevant information;
- identifying missing or ambiguous required information;
- generating relevant clarification questions;
- collecting customer responses;
- updating the evolving request information; and
- determining when sufficient required information has been collected.

---

### 7.4.6 Structured Service Request Generation

Defines requirements related to:

- converting refined request information into a structured representation;
- extracting relevant attributes from customer input;
- preserving relevant request context; and
- preparing structured information for provider evaluation.

---

### 7.4.7 Customer Priorities

Defines requirements related to:

- allowing customers to specify supported priorities;
- incorporating relevant priorities into provider evaluation where applicable; and
- ensuring priorities do not override mandatory eligibility requirements.

---

### 7.4.8 Provider Candidate Retrieval

Defines requirements related to:

- identifying potentially relevant providers;
- retrieving candidates using relevant request and provider information; and
- preparing candidates for further eligibility and suitability evaluation.

---

### 7.4.9 Provider Eligibility Filtering

Defines requirements related to:

- evaluating mandatory provider requirements;
- excluding incompatible providers;
- distinguishing eligibility from suitability; and
- ensuring ineligible providers do not proceed to detailed ranking.

---

### 7.4.10 Provider Suitability Evaluation and Ranking

Defines requirements related to:

- evaluating eligible providers against the specific service request;
- considering relevant request and provider characteristics;
- applying supported customer priorities;
- calculating or determining relative suitability; and
- producing a ranked recommendation list.

---

### 7.4.11 Provider Recommendations and Explanations

Defines requirements related to:

- presenting recommended providers to customers;
- displaying relevant provider information;
- presenting the broader ranked recommendation list;
- automatically identifying the top 5 providers for initial notification; and
- providing understandable explanations for recommendations.

---

### 7.4.12 Service Opportunity and Provider Notification

Defines requirements related to:

- creating service opportunities for selected providers;
- automatically notifying the top 5 suitable providers;
- allowing customers to notify additional providers from the recommendation list;
- preventing duplicate active opportunities for the same provider and request; and
- managing provider access to relevant request information.

---

### 7.4.13 Provider Responses and Quotations

Defines requirements related to:

- viewing service opportunities;
- declining opportunities;
- submitting quotations;
- managing quotation information;
- displaying submitted quotations to customers; and
- handling the status of provider participation.

For the current prototype, quotation editing, quotation withdrawal, and explicit customer rejection of individual quotations are excluded.

---

### 7.4.14 Customer–Provider Communication

Defines requirements related to:

- enabling relevant communication between customers and providers;
- restricting communication access to relevant participants; and
- maintaining communication within the applicable service-request workflow.

---

### 7.4.15 Provider Selection

Defines requirements related to:

- allowing customers to review participating providers and quotations;
- selecting one provider;
- preventing multiple providers from being selected for the same request; and
- closing active opportunities for non-selected providers.

---

### 7.4.16 Simplified Service Agreement and Service Progress

Defines requirements related to:

- automatically creating a simplified Service Agreement record when a provider is selected;
- moving the selected service into the In Progress stage; and
- providing relevant service status information to the customer and selected provider.

The Service Agreement is a platform-level workflow record and is not intended to provide legal contract enforcement.

---

### 7.4.17 Service Completion

Defines requirements related to:

- allowing the selected provider to mark a service as completed;
- moving the service to Awaiting Completion Confirmation;
- allowing the customer to confirm completion; and
- marking the service as completed.

Advanced dispute handling is outside the current scope.

---

### 7.4.18 Reviews

Defines requirements related to:

- determining review eligibility after service completion;
- allowing customers and providers to review each other;
- submitting ratings and/or feedback according to the implemented review model; and
- displaying review information where applicable.

Double-blind review release and advanced moderation are outside the current scope.

---

### 7.4.19 Basic Administration

Defines the minimum administrative functionality required for the prototype, including relevant support for:

- user account management;
- provider information oversight where implemented;
- service category management; and
- basic platform data management.

Comprehensive enterprise administration, advanced moderation, and large-scale operational tooling are outside the scope of the current prototype.

---

## 7.5 Functional Requirement Dependencies

Several functional requirement areas depend on the completion of earlier product capabilities.

The primary dependency flow is:

```text
Authentication and Account Management
        ↓
Customer and Provider Profiles
        ↓
Service Request Creation
        ↓
AI-Assisted Requirement Refinement
        ↓
Structured Service Request
        ↓
Provider Retrieval
        ↓
Eligibility Filtering
        ↓
Suitability Evaluation and Ranking
        ↓
Provider Recommendations
        ↓
Provider Notification and Service Opportunities
        ↓
Provider Responses and Quotations
        ↓
Customer–Provider Communication
        ↓
Provider Selection
        ↓
Simplified Service Agreement / In Progress
        ↓
Service Completion
        ↓
Reviews
```

This dependency structure does not require every feature to be implemented as a separate technical module. It represents the logical order in which the core product workflow depends on the availability of functionality.


# 7. Functional Requirements

## 7.1 Overview

This section defines the major functional areas required by the Intelligent Service Request and Provider Recommendation Platform. These functional areas support the complete service-acquisition process, beginning with user access and profile creation and continuing through service request creation, requirement refinement, provider evaluation, recommendation, provider selection, service completion, and reviews.

The following subsections provide an overview of the functionality required in each area. Detailed functional requirements, business rules, validations, and acceptance criteria will be defined in the subsequent sections where necessary.

---

## 7.2 Authentication and Account Management

The platform shall provide the functionality required for users to create accounts, authenticate, and access the system according to their role. The primary user roles are Customer, Service Provider, and Platform Administrator.

This functional area includes:

- user registration;
- login and logout;
- role-based access to relevant platform functionality; and
- basic account management required for the prototype.

---

## 7.3 Customer Profile Management

The platform shall allow customers to create and manage the information required for their participation in the system.

Customers shall be able to:

- manage their relevant profile information;
- create and access service requests;
- view the status and progress of their requests; and
- access relevant quotations, selected providers, and completed services.

The exact profile information and management rules will be defined in the detailed requirements for this functional area.

---

## 7.4 Service Provider Profile Management

The platform shall allow service providers to create and maintain professional profiles. Provider profile information is an important input to the provider retrieval, eligibility, and suitability evaluation processes.

Relevant information may include:

- service categories;
- skills and areas of expertise;
- professional experience;
- portfolio information;
- location and service areas;
- availability; and
- other information relevant to provider evaluation.

Providers shall be able to manage the information included in their professional profiles according to the functionality implemented in the prototype.

---

## 7.5 Service Request Creation and Management

The platform shall allow customers to create service requests by providing an initial description of their required service. The request will then progress through the lifecycle defined in Section 6.

The platform shall support:

- creating a new service request;
- saving unfinished requests as local browser drafts;
- continuing an unfinished draft;
- permanently deleting a draft; and
- cancelling an active request before a provider is selected.

For the academic prototype, request editing after the request enters provider evaluation is outside the current scope.

---

## 7.6 AI-Assisted Requirement Refinement

The platform shall assist customers in transforming an initial service description into a sufficiently detailed and structured service request.

The refinement process shall involve analysing the available request information, identifying missing or unclear required details, and asking relevant clarification questions based on the characteristics of the specific request.

The customer shall not be allowed to proceed to provider evaluation until all required information for the request has been collected.

---

## 7.7 Structured Service Request Generation

After the refinement process is completed, the platform shall create a structured representation of the service request.

This representation shall contain the information required for subsequent provider evaluation, which may include:

- service category;
- required skills or expertise;
- location;
- budget information;
- deadlines or urgency;
- customer priorities; and
- other relevant request-specific requirements.

The structured service request shall serve as the primary input for provider retrieval, eligibility filtering, suitability evaluation, and recommendation.

---

## 7.8 Provider Retrieval and Evaluation

The platform shall identify potentially relevant service providers and evaluate them against the structured service request.

The evaluation process shall include:

1. retrieving potentially relevant provider candidates;
2. applying mandatory eligibility requirements;
3. excluding providers who do not satisfy required conditions;
4. evaluating the suitability of eligible providers; and
5. ranking suitable providers according to their relevance to the specific request.

The evaluation process shall maintain the distinction between provider eligibility and provider suitability.

---

## 7.9 Provider Recommendations and Explanations

The platform shall present the resulting provider recommendations to the customer as a ranked list of suitable providers.

Each recommendation should provide relevant provider information and an understandable explanation of the main factors that contributed to the recommendation. These explanations are intended to support customer decision-making and must not imply a guarantee of service quality or successful service completion.

The platform provides decision support, while the final provider-selection decision remains with the customer.

---

## 7.10 Service Opportunities and Provider Notifications

After provider recommendations are generated, the platform shall automatically notify the top five suitable providers about the relevant service opportunity.

The customer shall also be able to view the broader recommendation list and manually select additional recommended providers to receive the opportunity.

A provider may receive only one active service opportunity for the same service request. Providers retain the right to decide whether to participate in the opportunity.

---

## 7.11 Provider Responses and Quotations

A provider who receives a service opportunity shall be able to either decline the opportunity or submit a quotation.

The customer shall be able to review submitted quotations together with the relevant provider information before selecting a provider.

For the current prototype:

- there is no separate "Interested" state;
- submitting a quotation represents the provider's willingness to participate;
- submitted quotations cannot be edited or withdrawn; and
- customers cannot explicitly reject individual quotations.

If a provider does not respond or declines the opportunity, the request remains active, and the customer may select additional providers from the broader recommendation list.

---

## 7.12 Customer–Provider Communication

The platform shall support communication between customers and providers who are participating in the relevant service-acquisition process.

Communication shall be limited to the relevant participants and associated with the applicable service request or service relationship. The detailed communication features and interaction rules will be defined separately.

---

## 7.13 Provider Selection

The customer shall be able to select one provider from the available participating providers and submitted quotations.

The platform shall ensure that only one provider can be selected for a service request. When a provider is selected:

- a simplified Service Agreement record is created;
- the selected service moves to the In Progress stage; and
- active opportunities for all other providers are closed.

The non-selected providers shall no longer have the request available in their active workflow.

---

## 7.14 Service Progress and Completion

After provider selection, the service shall be considered In Progress within the platform.

When the provider considers the service complete, the provider shall mark it as completed. The request shall then move to the Awaiting Completion Confirmation stage.

The customer must confirm completion before the service is marked as Completed.

Advanced dispute handling, post-agreement cancellation, and other complex service-management functionality are outside the scope of the current prototype.

---

## 7.15 Reviews

After a service is marked as Completed, both the customer and the selected provider shall become eligible to submit a review of each other.

The review functionality shall support basic post-service feedback appropriate to the academic prototype. Advanced functionality such as double-blind review release, complex moderation, and review-dispute handling is outside the current scope.

---

## 7.16 Basic Administration

The platform shall provide the basic administrative functionality required to support and manage the prototype.

This may include management or oversight of:

- user accounts;
- provider information;
- service categories; and
- other relevant platform data.

Advanced enterprise administration, large-scale moderation, and complex operational management are outside the current project scope.

# 8. Authentication and Account Management

## 8.1 Overview

The platform shall provide authentication and account management functionality to allow users to register, log in, and access the system according to their assigned role.

For the current academic prototype, authentication shall use **Supabase Auth** with email and password. The authentication functionality is intentionally limited to the core requirements necessary to support secure account access and role-based platform functionality.

---

## 8.2 User Registration

The platform shall allow new users to register using:

- email address;
- password; and
- user role selection.

During registration, a user shall select one of the following roles:

- Customer; or
- Service Provider.

Each account shall have only one role.

Platform Administrator shall not be available as a public registration option.

After successful registration, the user account shall be created through Supabase Auth.

---

## 8.3 Automatic Login and Role-Based Redirection

After successful registration, the user shall automatically be logged into the platform.

The platform shall then redirect the user to the appropriate role-specific profile setup process.

The initial flow shall be:

```text
User Registration
      ↓
Select Role
(Customer / Service Provider)
      ↓
Enter Email and Password
      ↓
Account Created
      ↓
Automatically Logged In
      ↓
Role-Specific Profile Setup
```

Customers shall be directed to customer profile setup, while service providers shall be directed to service provider profile setup.


## 8.4 User Login

Registered users shall be able to log in using their registered email address and password.

After successful authentication, the platform shall provide access to the functionality available for the user's assigned role.

If authentication fails, the platform shall provide an appropriate error message and shall not grant access to protected functionality.


## 8.5 Role-Based Access

The platform shall restrict access to functionality according to the user's assigned role.

Customers shall have access to functionality related to:

- customer profile management;
- service request creation and management;
- provider recommendations;
- quotations;
- provider selection;
- service progress;
- completion confirmation; and
- reviews.

Service Providers shall have access to functionality related to:

- professional profile management;
- service opportunities;
- provider responses;
- quotation submission;
- service progress;
- service completion; and
- reviews.

Users shall not be able to access functionality intended exclusively for another role.

## 8.6 Account Role Rules

The role selected during registration shall define the user's account type for the current prototype.

The platform shall not support:

- multiple roles within one account;
- switching between Customer and Service Provider roles after registration; or
- creating a public Platform Administrator account.

Role changes and multi-role account support are outside the scope of the current prototype.


## 8.7 Password and Credential Handling

User authentication credentials shall be handled through Supabase Auth.

The application shall not directly store user passwords in its own database tables.

Detailed password-management functionality, including password recovery and reset workflows, is outside the scope of the current prototype.


## 8.8 Logout

Authenticated users shall be able to log out of the platform.

After logout, the user's authenticated session shall end, and access to protected platform functionality shall require authentication again.


## 8.9 Prototype Scope Limitations

The following authentication and account-management functionality is outside the scope of the current academic prototype:

- email verification;
- password recovery;
- password reset functionality;
- social or third-party authentication;
- multi-factor authentication;
- multiple roles within a single account; and
- user-initiated role switching.

These features may be considered for future development if required.

# 9. Customer Profile Management

## 9.1 Overview

The platform shall allow customers to create, view, and manage their profile information. Customer profile information shall be kept separate from service-request information, as service-specific details such as location may vary between requests.

---

## 9.2 Profile Information

The customer profile shall include:

- Full name;
- Email address provided through the authenticated account; and
- Optional manually entered location.

Phone numbers and user-uploaded profile pictures are not supported in the current prototype.

The platform may display a generated avatar for the customer instead of supporting profile image uploads.

---

## 9.3 Profile Setup and Editing

After registration, a customer shall complete the required profile setup before accessing the main customer functionality.

Customers shall be able to view and edit their profile information after setup.

For the current prototype:

- the email address cannot be changed through profile management; and
- the account role cannot be changed after registration.

---

## 9.4 Location Information

The optional location stored in the customer profile represents general profile information only and shall not be treated as the location for every service request.

Service locations shall be handled separately for each request. This allows customers to create requests for services required at different locations.

For offline or in-person service requests, a service location shall be required. The platform shall first attempt to obtain the customer's current location through browser location services. If the location is unavailable or permission is denied, the customer shall be able to manually enter the required service location.

For online or remote service requests, a physical service location shall not be required.

---

## 9.5 Customer Service Activity

Customers shall be able to access their relevant service activity through the platform, including:

- active service requests;
- provider recommendations;
- submitted quotations;
- selected providers;
- services in progress;
- services awaiting completion confirmation; and
- completed services and eligible reviews.

The availability of each item shall depend on the current stage of the service request lifecycle defined in Section 6.


# 10. Service Provider Profile Management

## 10.1 Overview

The platform shall allow service providers to create, view, and manage professional profiles. Provider profile information shall provide the structured information required for provider retrieval, eligibility filtering, suitability evaluation, and customer decision-making.

Providers shall complete the required profile setup after registration before participating in the service-acquisition process.

---

## 10.2 Profile Information

The service provider profile shall include relevant professional information, including:

- Full name;
- Email address provided through the authenticated account;
- Professional location;
- Service categories;
- Relevant skills;
- Total years of experience;
- Individual experience entries;
- Availability status; and
- Service delivery preferences and service area.

Portfolio functionality is not supported in the current prototype.

The platform may display a generated avatar instead of supporting user-uploaded profile pictures.

---

## 10.3 Service Categories and Skills

Providers shall select their service categories and relevant skills from predefined options provided by the platform.

Using predefined categories and skills shall support consistent provider information and improve the accuracy of provider retrieval and evaluation.

The available skills may be related to the service categories selected by the provider.

---

## 10.4 Professional Experience

Providers shall provide their total years of professional experience.

Providers may also add individual experience entries. Experience entries are optional and may remain empty, allowing providers with no previous professional experience to create a profile.

When an experience entry is added, it shall include relevant structured information such as:

- Job title or role;
- Company or organisation;
- Start and end dates, or an indication that the provider is currently working in the role; and
- A concise description of the relevant responsibilities or work performed.

Providers may upload supporting images for individual experience entries. These images shall be available for customers to view as supporting evidence of the provider's claimed experience.

Supporting images shall not be used as input for provider retrieval, eligibility filtering, or suitability evaluation.

---

## 10.5 Provider Location and Service Area

The platform shall obtain the provider's location by first requesting access to browser location services.

If the location is unavailable or the provider denies permission, the provider shall be able to manually enter their location.

Providers shall define their service delivery preference as one of the following:

- Remote;
- In-Person; or
- Both.

Providers offering In-Person services shall define a service radius in kilometres from their location.

For providers offering Both remote and in-person services, the service radius shall apply only to in-person services.

Remote services shall not be restricted by a physical service radius.

Multiple separate service areas are not supported in the current prototype.

---

## 10.6: Preferred Job Budget Levels

Providers shall be able to select one or more preferred job budget levels based on the type of service requests they prefer to receive.

The available budget levels shall be:

- Low;
- Mid; and
- High.

A provider may select multiple preferred budget levels.

These preferences shall represent the provider's preferred type of service opportunities and shall be used as a suitability factor during provider evaluation. A provider shall not be automatically excluded from a request solely because the request's budget level does not match the provider's selected preferences.

## 10.7 Availability

Providers shall have one of two availability states:

- Available; or
- Unavailable.

A provider may work on only one active platform service at a time.

When a provider is selected for a service and the service enters the In Progress stage, the platform shall automatically make the provider unavailable. This provider shall not be considered available for additional service opportunities while the active service is in progress.

After the active service is completed, the provider shall become available again unless the provider has manually set their availability to Unavailable.

---

## 10.8 Profile Editing

Providers shall be able to view and edit their professional profile information after completing profile setup.

For the current prototype:

- the email address cannot be changed through profile management; and
- the account role cannot be changed after registration.

Changes to relevant professional information shall be reflected in future provider evaluation and recommendation processes.

---

# 11. Service Request Creation and Management

## 11.1 Overview

The platform shall allow customers to create and manage multiple service requests. Each request shall represent an independent service need and shall progress through the service-acquisition lifecycle defined in Section 6.

A request shall begin with a simple natural-language description. The platform shall then use the requirement refinement process to collect and structure the information required for provider evaluation.

---

## 11.2 Initial Request Creation

A customer shall begin a new service request by providing an initial natural-language description of the required service.

The customer shall not be required to select a service category or service delivery type at the beginning of the process. The platform shall analyse the description to identify relevant information, including the likely service category and whether the service is expected to be Remote or In-Person.

When this information cannot be determined with sufficient clarity, the platform shall request clarification during the requirement refinement process.

---

## 11.3 Request Information

The platform shall collect the information required to understand and evaluate the specific service request. The required information may vary depending on the type and characteristics of the requested service.

Relevant information may include:

- service category;
- required skills or expertise;
- service description and requirements;
- service delivery type;
- service location for In-Person services;
- budget or budget range, when relevant; and
- contextual budget level determined based on the budget in relation to the specific service requirements.
- deadline, when relevant; and
- other request-specific requirements identified during refinement.

The customer shall not be allowed to proceed to provider evaluation until all required information for the specific request has been collected.

---


## 11.4 Service Location

Service location shall be managed separately for each service request.

For an In-Person service request, a service location shall be required. The platform shall first attempt to obtain the customer's current location through browser location services.

If the location is unavailable or permission is denied, the customer shall be able to manually enter the required service location.

For Remote services, a physical service location shall not be required.

The service location of a request shall not automatically depend on the optional location stored in the customer's profile.

---

## 11.5 Request Media Attachments

Customers shall be able to attach relevant media to a service request when it helps explain the required service.

For example, a customer may attach an image of a damaged or malfunctioning item to provide additional context to a service provider.

Attached media shall remain associated with the relevant service request and shall be available to participating providers where required by the service-acquisition workflow.

---

## 11.6 Draft Management

A customer may leave a request unfinished and save its progress as a draft.

For the current prototype:

- only one unfinished draft may exist at a time;
- draft information shall be stored in the browser's local storage;
- the customer shall be able to return and continue the draft later; and
- the customer may permanently delete the draft to create a new request.

Deleting a draft shall permanently remove the locally stored draft information.

Draft information may also be lost if the browser's local storage is cleared.

A draft shall not enter provider evaluation or become visible to service providers.

---

## 11.7 Multiple Service Requests

Customers shall be allowed to create and manage multiple service requests at the same time.

Each service request shall be treated independently and may have its own:

- requirements;
- service location;
- provider recommendations;
- notified providers;
- quotations;
- selected provider; and
- lifecycle status.

The one-draft limitation applies only to unfinished requests stored locally and does not limit the number of active or completed service requests a customer may have.

---

## 11.8 Request Cancellation

A customer shall be able to cancel a service request at any time before a provider is selected and the simplified Service Agreement is created.

When a request is cancelled:

- the request shall stop progressing through the active service-acquisition workflow;
- active service opportunities for providers shall be closed; and
- no provider can subsequently be selected for the cancelled request.

Post-agreement cancellation is outside the scope of the current prototype.

---

## 11.9 Request Editing

For the current prototype, customers shall not be able to edit a request after it enters the provider evaluation process.

Before provider evaluation, the customer may provide or update information as part of the ongoing request creation and requirement refinement process.

Advanced request editing and re-evaluation after provider recommendations have been generated are outside the current scope.

# 12. AI-Assisted Requirement Refinement

## 12.1 Overview

The platform shall use AI-assisted conversational refinement to help customers transform an initial natural-language service description into a sufficiently detailed service request.

The refinement process shall identify missing, unclear, or relevant information based on the specific service being requested. The platform shall not use a fixed questionnaire or a fixed number of questions for every request.

---

## 12.2 Request Analysis and Clarification

After receiving the customer's initial service description, the platform shall analyse the request to identify:

- the likely service category;
- the likely service delivery type;
- information already provided by the customer;
- missing or unclear information; and
- additional information relevant to understanding the specific service need.

The platform shall identify the service category and delivery type from the customer's description where possible. If the information cannot be determined with sufficient clarity, the AI shall ask the customer for clarification.

---

## 12.3 Conversational Refinement

The AI shall collect additional information through a conversational process.

The refinement process shall:

1. analyse the information currently available;
2. identify the next relevant information required or useful for the request;
3. ask one clarification question at a time;
4. update its understanding based on the customer's response; and
5. continue until sufficient information has been collected.

Each question shall be relevant to the specific request and may depend on information provided in previous responses.

The number of questions shall not be fixed and may vary depending on the complexity and characteristics of the requested service.

---

## 12.4 Required and Optional Information

The platform shall distinguish between essential information required to understand and process a service request and additional information that may improve the request without being essential.

Customers shall provide a response to each clarification question. However, customers shall not be required to provide specific information that they genuinely do not know or cannot obtain.

For example, a customer may respond with information such as:

- "I don't know";
- "I'm not sure"; or
- another relevant explanation.

The AI shall use this response to continue the refinement process where the missing information is not essential.

Only essential information required for the specific request must be sufficiently available before the request can proceed to provider evaluation.

For example, for an AC repair request:

- a description of the problem may be essential;
- the service location may be essential for an in-person service;
- the AC model may be useful but can remain unknown; and
- additional technical details may be collected only when relevant.

---

## 12.5 Determining Refinement Completion

The platform shall determine when sufficient information has been collected for the specific service request.

The request shall be considered ready for provider evaluation only when the essential information required to understand and evaluate the request has been collected.

The AI shall not proceed based on a fixed number of answered questions. The completion of refinement shall depend on whether the available information is sufficient for the specific request.

---

## 12.6 Structured Request Generation and Review

After the refinement process is completed, the platform shall generate a structured summary of the service request based on the information collected from the customer.

The summary shall present the relevant information required for the next stages of the service-acquisition process.

Before proceeding to provider evaluation, the customer shall be able to review the generated request summary and correct any inaccurate or misunderstood information.

The customer shall confirm the request after reviewing the summary.

Once confirmed and submitted for provider evaluation, the request editing restrictions defined in Section 11 shall apply.

---


## 12.7 Customer Priorities

After the service requirements have been refined and confirmed, the platform shall collect the customer's priorities for provider selection.

Customer priorities shall represent the factors that are most important to the customer when evaluating suitable providers.

The priorities shall be collected separately from the service requirement refinement process to maintain a distinction between:

- **what service is required**; and
- **what matters most when selecting a provider**.

The collected priorities shall be used as relevant input during provider suitability evaluation and ranking. Customer priorities shall not override mandatory eligibility requirements.

Before collecting customer priorities, the platform shall collect the customer's budget or budget range where it is relevant to the service request.

The provided budget shall be evaluated in relation to the finalized service requirements and request scope. The platform shall determine a contextual budget level of Low, Mid, or High for use during provider suitability evaluation.

The budget level shall not be determined solely from the monetary amount. The classification shall consider the specific type, scope, complexity, and requirements of the requested service.

After the budget information has been finalized, the platform shall collect the customer's priorities for provider selection.

---

## 12.8 Refinement Flow

The overall AI-assisted refinement process shall follow the following flow:

```text
Initial Service Description
        ↓
AI Analyses Request
        ↓
AI Identifies Missing or Relevant Information
        ↓
AI Asks a Relevant Question
        ↓
Customer Provides a Response
        ↓
AI Updates Request Understanding
        ↓
More Information Needed?
    ↙                  ↘
  Yes                   No
   ↓                     ↓
Ask Next Question    Generate Structured Request Summary
                            ↓
                   Customer Reviews and Corrects
                            ↓
                     Customer Confirms Request
                            ↓
                  Customer Provides Budget
                            ↓
          Budget Evaluated Relative to Request Scope
                            ↓
            Contextual Budget Level Determined
                     (Low / Mid / High)
                            ↓
                  Collect Customer Priorities
                            ↓
                   Proceed to Provider Evaluation
```

## 12.9 Scope Limitations

The AI-assisted refinement process is intended to support requirement understanding and information collection. It does not make the final provider-selection decision on behalf of the customer.

The current prototype focuses on conversational requirement refinement, request structuring, and collecting information required for provider evaluation. More advanced capabilities, such as automatic request modification after provider evaluation, are outside the current scope.

# 13. Structured Service Request Generation

## 13.1 Overview

After the AI-assisted requirement refinement process is completed, the platform shall generate a structured representation of the service request.

The structured request shall organize the information collected from the customer's initial description, clarification responses, and confirmed request summary into a format that can be used consistently in the subsequent provider retrieval, eligibility filtering, suitability evaluation, and recommendation processes.

The original customer description and relevant refinement context shall also be retained to preserve information that may not be fully represented by individual structured fields.

---

## 13.2 Dynamic Request Structure

The structure of a service request shall be dynamic and depend on the characteristics of the requested service.

The platform shall not require every service request to contain the same set of fields. Different service categories may require different information for meaningful provider evaluation.

Relevant structured information may include:

- service category;
- service description;
- required skills or expertise;
- service delivery type;
- service location, where applicable;
- customer-provided budget or budget range, where relevant;
- contextual budget level, where applicable;
- deadline, where relevant; and
- other service-specific requirements identified during the refinement process.

The structured request shall contain the information necessary to represent the customer's confirmed service need while allowing additional category-specific information to be included when required.

---

## 13.3 Original Request Context

The customer's original service description and relevant refinement responses shall be retained alongside the structured request.

The structured representation shall be the primary input for the provider evaluation process, while the original context may be retained to preserve additional details and meaning that may not be fully captured by structured fields.

---

## 13.4 Unknown or Unavailable Information

When the customer indicates that a non-essential piece of information is unknown or unavailable, the platform shall record this explicitly.

Unknown information shall not be treated in the same way as information that has not yet been collected.

For example:

- **Not collected** indicates that the information has not yet been requested or determined.
- **Unknown** indicates that the information was requested but the customer could not provide it.

This distinction shall allow the platform to determine whether additional refinement is required without incorrectly treating unavailable information as incomplete information.

---

## 13.5 Media Attachments

Media attached to a service request shall remain associated with the relevant request and be retained as part of its overall context.

For the current prototype, request media shall primarily support provider understanding of the required service and shall be made available to relevant participating providers.

Media attachments are not required to be used as input for provider retrieval, eligibility filtering, suitability evaluation, or ranking.

Advanced media analysis is outside the scope of the current prototype.

---

## 13.6 Request Storage and Use

After the customer confirms the refined request, the structured request shall be stored and used as the primary representation of the service requirements for subsequent processing.

The structured information shall support:

- provider candidate retrieval;
- mandatory eligibility filtering;
- provider suitability evaluation;
- provider ranking;
- recommendation generation; and
- communication of relevant service requirements to participating providers.

The internal structured representation used for evaluation does not need to be presented directly to providers. Providers shall instead receive the relevant service information in a clear, customer-readable format appropriate to the service opportunity.

Where a budget is relevant to the request, both the customer-provided budget information and the contextual budget level shall be retained.

The contextual budget level shall be determined in relation to the specific service requirements and shall not replace the original budget amount or range.

Both forms of information may be used during provider suitability evaluation and recommendation.

# 14. Provider Retrieval and Eligibility Filtering

## 14.1 Overview

After a service request has been refined and structured, the platform shall identify potentially relevant service providers and determine which providers are eligible to participate in the request.

This stage shall focus on objective compatibility requirements rather than determining which provider is the best match. Eligible providers shall proceed to the subsequent suitability evaluation and ranking process.

The platform shall maintain a clear distinction between:

- **Eligibility**, which determines whether a provider can satisfy the fundamental requirements of the request; and
- **Suitability**, which determines how well an eligible provider matches the specific request.

---

## 14.2 Provider Candidate Retrieval

The platform shall retrieve potentially relevant providers using the information contained in the structured service request.

The initial candidate pool shall consider relevant factors such as:

- matching service category;
- relevant skills;
- compatibility with the required service delivery type;
- location and service radius for In-Person services; and
- current provider availability.

Only providers who are currently available shall be considered for new service opportunities.

For Remote services, providers shall not be restricted by physical service location or service radius.

---

## 14.3 Mandatory Eligibility Filtering

The retrieved provider candidates shall be evaluated against the mandatory requirements of the specific service request.

A provider may be considered eligible when the provider:

- supports the required service category;
- can provide the required service delivery type;
- is currently available; and
- satisfies relevant location or service-area requirements for an In-Person service.

Providers who do not satisfy mandatory eligibility requirements shall be excluded from the exact-match candidate pool.

---

## 14.4 Eligibility and Suitability Separation

Eligibility filtering shall determine whether a provider can reasonably participate in the requested service.

Provider suitability shall be evaluated separately and shall determine how well each eligible provider matches the specific requirements of the customer.

Factors such as the degree of skill relevance, professional experience, customer priorities, and other comparative characteristics shall affect provider suitability and ranking rather than basic eligibility, unless a specific requirement is explicitly mandatory for the request.

---

## 14.5 Handling Unknown or Optional Request Information

Non-essential information that is unknown or unavailable shall not automatically exclude a provider from the candidate pool.

A provider shall not be considered ineligible solely because the customer could not provide optional information that may otherwise have helped improve the precision of the evaluation.

Unknown or unavailable information may reduce the level of detail available for subsequent suitability evaluation but shall not be treated as an unmet mandatory requirement.

---

## 14.6 No Exact Match

If no providers satisfy all mandatory eligibility requirements, the platform shall inform the customer that no exact provider match is currently available.

The platform shall then identify and present alternative providers who offer services within the relevant service category but do not fully satisfy the exact eligibility requirements.

These providers shall be clearly distinguished from exact matches so that the customer understands that they are alternatives rather than fully eligible matches.

The customer may review and manually choose to approach one or more of these alternative providers.

This fallback process shall not automatically treat alternative providers as exact matches or bypass the normal provider selection process.

# 15. Provider Suitability Evaluation and Ranking

## 15.1 Overview

After eligible providers have been identified through the provider retrieval and eligibility filtering process, the platform shall evaluate and compare the suitability of those providers for the specific service request.

Unlike eligibility filtering, suitability evaluation shall determine how well each eligible provider matches the customer's requirements, preferences, and priorities.

The platform shall use a hybrid evaluation approach combining structured scoring with AI-assisted analysis of request-specific context.

---

## 15.2 Suitability Factors

Provider suitability shall be evaluated using relevant factors available for the specific service request.

These factors may include:

- relevance of the provider's skills to the requested service;
- relevance of the provider's professional experience and experience history;
- compatibility between the request's contextual budget level and the provider's preferred job budget levels;
- provider reviews and ratings, where available;
- relevant completed service history on the platform, where applicable;
- customer-ranked provider selection priorities; and
- other request-specific factors identified through AI-assisted analysis.

Supporting images attached to provider experience entries shall not be used as evaluation input. They shall remain available for customers to review as supporting evidence.

---

## 15.3 Skill and Experience Relevance

The platform shall evaluate how closely a provider's skills and professional experience relate to the specific requirements of the service request.

Evaluation shall consider the relevance of:

- selected provider skills;
- service categories;
- total professional experience;
- individual experience entries; and
- descriptions of previous roles and responsibilities.

The evaluation shall focus on the relevance of experience to the specific request rather than relying only on the provider's total years of experience.

A provider with fewer years of experience but highly relevant experience may therefore be considered more suitable than a provider with more experience in unrelated areas.

---

## 15.4 Budget-Level Compatibility

Where a contextual budget level has been determined for a service request, the platform shall evaluate its compatibility with the provider's preferred job budget levels.

A matching budget preference shall contribute positively to the provider's suitability.

A provider shall not automatically be excluded solely because the request's budget level does not match the provider's preferred budget levels.

Budget preference compatibility shall therefore influence ranking rather than act as a mandatory eligibility requirement.

---

## 15.5 Reviews and Platform History

Provider reviews and ratings shall be considered as positive suitability factors when relevant review history is available.

Providers with stronger relevant reviews and ratings may receive an advantage during suitability evaluation.

Providers with no reviews or completed platform service history shall not automatically be treated as having poor performance or receive a negative evaluation solely because they are new to the platform.

The absence of review information shall be treated as unavailable or insufficient information rather than a negative rating.

---

## 15.6 Customer Priority Ranking

The platform shall allow customers to rank the factors that are most important to them when selecting a provider.

The customer's priority ranking shall influence how relevant suitability factors are weighted during the final provider ranking.

For example, if a customer considers experience more important than reviews, experience-related factors shall have greater influence on the provider ranking than review-related factors.

Customer priorities shall influence the ranking of eligible providers but shall not override mandatory eligibility requirements.

---

## 15.7 AI-Assisted Context Analysis

AI-assisted analysis may be used to evaluate qualitative and request-specific information that cannot be fully assessed through simple structured comparisons.

This may include analysing:

- the relationship between the specific service requirements and provider skills;
- the relevance of professional experience descriptions;
- request-specific expertise requirements; and
- other contextual similarities between the service request and provider information.

AI-assisted analysis shall support the suitability evaluation process and shall be combined with structured evaluation factors.

The platform shall not rely solely on AI-generated qualitative judgement when ranking providers.

---

## 15.8 Final Provider Ranking

The final provider ranking shall be determined by combining:

- mandatory eligibility results;
- structured suitability factors;
- AI-assisted contextual analysis; and
- the customer's ranked priorities.

Only eligible providers shall be included in the exact-match suitability ranking.

The resulting ranking shall represent the relative suitability of providers for the specific request and shall be used to determine the top provider recommendations.

The platform shall not make the final service-provider selection on behalf of the customer.

---

## 15.9 Suitability Evaluation Flow

The provider evaluation and ranking process shall follow the following flow:

```text
Eligible Providers
        ↓
Evaluate Skills and Experience Relevance
        ↓
Evaluate Budget-Level Compatibility
        ↓
Consider Reviews and Relevant Platform History
        ↓
AI-Assisted Request-Specific Context Analysis
        ↓
Apply Customer Priority Ranking
        ↓
Calculate Overall Provider Suitability
        ↓
Rank Eligible Providers
        ↓
Generate Top Provider Recommendations
```

# 16. Provider Recommendations and Selection

## 16.1 Overview

After eligible providers have been evaluated and ranked, the platform shall present provider recommendations to the customer based on the calculated suitability ranking.

The recommendation process shall support customer decision-making but shall not automatically select a provider. The final decision to approach and later select a provider shall remain with the customer.

---

## 16.2 Top Provider Recommendations

The platform shall prominently display the top five highest-ranked eligible providers as the primary recommendations.

If fewer than five eligible providers are available, all eligible providers shall be displayed and considered for notification.

Customers shall also be able to browse and view additional eligible providers beyond the top five recommendations.

---

## 16.3 Recommendation Information

Each recommended provider shall display relevant information to support the customer's decision, including:

- provider name and generated avatar;
- relevant professional information;
- calculated suitability score;
- relevant experience and review information, where available; and
- the most prominently matching skills or expertise.

The platform shall provide a concise predefined explanation of the recommendation based on the evaluation results.

The explanation shall use relevant matching information generated from the platform's evaluation algorithm, such as prominently matching skills, rather than a lengthy AI-generated description.

---

## 16.4 Provider Suitability Score

The platform shall display the suitability score calculated by the backend for each recommended provider.

The score shall represent the provider's relative suitability based on the evaluation factors defined in Section 15 and shall support comparison between eligible providers.

The displayed score shall not represent a guarantee of service quality or a probability of successful service completion.

---

## 16.5 Automatic Provider Notification

The top five recommended providers shall automatically receive the same service opportunity notification at the same time.

If fewer than five eligible providers are available, all eligible providers shall receive the notification.

The service request shall remain open for responses from notified providers until the customer selects a provider or the request is otherwise closed.

---

## 16.6 Additional Provider Selection

Customers shall be able to manually select and approach additional eligible providers beyond the top five recommendations.

A provider manually selected by the customer shall receive the same service opportunity and be able to participate in the subsequent provider response and quotation process.

Additional provider selection shall allow customers to consider providers beyond the automatically notified recommendations without changing the underlying provider ranking.

---

## 16.7 Customer Control

Provider recommendations and suitability scores shall support the customer's decision-making process.

The platform shall not automatically select or assign a provider based on the ranking.

The customer may:

- review the recommended providers;
- compare provider information;
- approach additional eligible providers; and
- make the final provider selection from the providers participating in the request.

Provider selection shall occur through the subsequent quotation and provider-response process.

# 17. Provider Response and Quotation Submission

## 17.1 Overview

Service providers who receive a service opportunity shall be able to review the relevant request information and decide whether to respond by submitting a quotation or declining the opportunity.

There shall be no separate Interested or preliminary response state.

---

## 17.2 Service Opportunity Review

A provider shall be able to view the relevant information required to understand the service opportunity before responding.

This information may include:

- service description and requirements;
- relevant service category and required skills;
- service delivery type;
- service location, where applicable;
- customer-provided budget information, where relevant;
- deadline or timing requirements, where relevant; and
- attached request media, where available.

The provider shall only receive information relevant to the service opportunity and required for deciding whether to provide the service.

---

## 17.3 Provider Response

A provider shall have two possible responses to a service opportunity:

- submit a quotation; or
- decline the opportunity.

A provider who declines the opportunity shall not be required to provide a reason.

For the current prototype, there shall be no fixed deadline for responding. The opportunity shall remain available until the customer selects a provider, cancels the request, or the request is otherwise closed.

---

## 17.4 Quotation Submission

A provider who wishes to offer the service shall submit one quotation for the relevant service request.

The quotation shall contain:

- quoted price;
- a short message or description; and
- estimated completion time or timeframe, where relevant.

The quotation functionality shall remain simple and shall focus only on the information required for the customer to compare provider offers.

---

## 17.5 Quotation Rules

Each provider shall be allowed to submit only one quotation for a service request.

After submission, a quotation shall not be editable or replaceable in the current prototype.

Advanced quotation functionality, including quotation revisions, negotiation, or multiple quotation versions, is outside the scope of the current prototype.

---

## 17.6 Request Closure After Provider Selection

When the customer selects a provider from the submitted quotations, the selected provider shall proceed to the service agreement and service-progress workflow.

The service opportunity shall then be removed or closed for all other participating providers, and no further responses or quotations shall be accepted for the request.

# 18. Customer Quotation Review and Provider Selection

## 18.1 Overview

Customers shall be able to review quotations submitted by providers participating in their service request and select the provider they wish to proceed with.

The provider recommendation ranking shall support the customer's decision but shall not restrict provider selection. The customer may select any provider who has submitted a quotation for the request.

---

## 18.2 Quotation Review

The platform shall present submitted quotations in a clear comparison view.

Relevant information may include:

- provider name and generated avatar;
- suitability score;
- relevant skills and professional experience;
- reviews and ratings, where available;
- quoted price;
- provider message; and
- estimated completion time or timeframe, where relevant.

This information shall allow customers to compare both the provider's suitability and the specific offer submitted for the requested service.

---

## 18.3 Provider Selection

The customer may select any provider who has submitted a quotation, including a provider who was manually approached beyond the initial top five recommendations.

The earlier provider ranking shall not automatically determine the final selection.

Customers shall not be required to reject individual quotations. Providers whose quotations are not selected shall simply remain unselected until the request is closed through provider selection or cancellation.

---

## 18.4 Waiting for Additional Quotations

Customers may wait for additional providers to submit quotations before making a selection.

The request shall remain open for participating providers until:

- the customer selects a provider;
- the customer cancels the request; or
- the request is otherwise closed.

The customer may select a provider at any time after receiving one or more quotations.

---

## 18.5 Request Closure After Selection

When the customer selects a provider, the selected provider shall proceed to the simplified service agreement and service-progress workflow.

The request shall be closed for all other participating providers. Their service opportunities shall be removed, and no further quotations or responses shall be accepted.

The selected provider shall become associated with the service request, and the provider shall no longer be available for additional active platform services.

Provider selection shall create the simplified service agreement and move the service into the **In Progress** stage.

# 19. Simplified Service Agreement and Service Progress

## 19.1 Overview

For the current prototype, selecting a provider shall automatically create a simplified service agreement between the customer and the selected provider.

The simplified agreement shall not function as a legal contract. Its purpose shall be to establish the selected provider as responsible for the service request and to move the service into the active service-progress workflow.

---

## 19.2 Agreement Creation

When the customer selects a provider from the submitted quotations:

- the selected provider shall be assigned to the service request;
- the simplified service agreement shall be automatically created;
- the service shall move to the **In Progress** stage;
- the selected provider shall become unavailable for additional active platform services; and
- the request shall be closed for all other participating providers.

No separate agreement approval, signing, or acceptance process shall be required in the current prototype.

---

## 19.3 Service Progress

After the simplified agreement is created, both the customer and the selected provider shall be able to view the service as **In Progress**.

For the current prototype, detailed progress-tracking functionality shall not be supported.

The platform shall use the following simplified service states:

- **In Progress**;
- **Completed by Provider**; and
- **Completion Confirmed by Customer**.

---

## 19.4 Provider Completion

When the provider considers the service completed, the provider shall mark the service as **Completed by Provider**.

The customer shall then be notified or otherwise able to view that the provider has marked the service as completed.

The service shall remain awaiting customer confirmation until the customer confirms completion.

---

## 19.5 Customer Completion Confirmation

The customer shall review the completion status and confirm when the service has been completed.

After customer confirmation, the service shall move to the **Completed** state.

The provider shall then become available for additional service opportunities, subject to the provider's own availability preference.

---

## 19.6 Scope Limitations

The current prototype shall not support:

- legally binding contracts;
- agreement negotiation or revision;
- digital signatures;
- payment processing;
- milestone tracking;
- detailed task or progress tracking;
- disputes or conflict resolution; or
- cancellation after a provider has been selected.

These capabilities may be considered for future development.

# 20. Review and Rating System

## 20.1 Overview

After a service has been completed and confirmed by the customer, both the customer and the service provider shall be able to review and rate each other.

Reviews shall support transparency and help users make more informed decisions. Provider review information may also be used as an input during future provider suitability evaluation and ranking.

---

## 20.2 Customer Review of Provider

Customers shall be able to review the selected service provider after service completion.

The review shall include:

- ratings for predefined aspects relevant to the service category or service type;
- an overall rating from 1 to 5 stars; and
- a mandatory written review.

The predefined rating aspects may vary depending on the type of service. For example, an AC repair service and a website development service may use different evaluation aspects.

The structured review format shall ensure that review information remains consistent and relevant to the type of service provided.

---

## 20.3 Provider Review of Customer

Service providers shall be able to review the customer after the service has been completed.

The review shall include:

- an overall rating from 1 to 5 stars; and
- a mandatory written review.

For the current prototype, provider reviews of customers shall use a simpler review structure than customer reviews of providers.

---

## 20.4 Review Submission

Both parties shall be able to submit their reviews independently after the service has been completed.

A user shall not be required to wait for the other party to submit a review before submitting their own review.

For the current prototype, reviews shall not be editable after submission.

---

## 20.5 Review Visibility

Submitted reviews and ratings shall be publicly visible to relevant platform users.

Provider reviews shall be available to customers when reviewing and comparing service providers.

Customer reviews shall be available to service providers where relevant.

The platform shall distinguish between the absence of reviews and negative review history.

---

## 20.6 Use of Provider Reviews in Future Evaluation

Provider reviews and ratings may contribute positively to future provider suitability evaluation and ranking as defined in Section 15.

The platform may consider relevant rating history and written review information when evaluating providers.

Providers with no reviews shall not automatically be treated as having poor performance. The absence of review history shall be treated as unavailable information rather than a negative evaluation.

---

## 20.7 Future Scope

Future versions of the platform may introduce AI-assisted analysis of written reviews.

This may include identifying recurring feedback patterns, analysing service-specific strengths and weaknesses, and extracting relevant insights from written review content to support more advanced provider evaluation and recommendation.

# 21. Notifications and Service Updates

## 21.1 Overview

The platform shall provide both in-app and email notifications to keep customers and service providers informed about important events and changes related to service requests and active services.

In-app notifications shall provide a persistent notification history within the platform. Email notifications shall act as an additional delivery channel for important platform events.

---

## 21.2 Customer Notifications

Customers shall receive notifications for relevant events, including:

- a provider submitting a quotation;
- the selected provider being confirmed for the service;
- the selected provider marking the service as completed; and
- the service being completed and the review process becoming available.

Notifications shall provide a clear indication of the relevant event and allow the customer to access the related request or service where applicable.

---

## 21.3 Provider Notifications

Service providers shall receive notifications for relevant events, including:

- receiving a new service opportunity through the automatic recommendation process;
- being manually approached by a customer for a service request;
- being selected by the customer to provide a service;
- the customer confirming completion of a service; and
- the service being completed and the review process becoming available.

---

## 21.4 Notification Delivery

Important platform events shall be delivered through both:

- in-app notifications; and
- email notifications.

In-app notifications shall be available through a notification area within the platform.

Email notifications shall be sent to the email address associated with the user's account.

The current prototype shall not support SMS or mobile push notifications.

---

## 21.5 Notification Status and History

Users shall be able to view their notification history and mark notifications as read.

Notifications shall remain available in the notification history and shall not automatically disappear after being read.

The current prototype shall not require advanced notification management, filtering, or user-configurable notification preferences.

# 22. Cancellation and Request Closure

## 22.1 Overview

Customers shall be able to cancel a service request at any time before selecting a provider.

Cancellation shall permanently close the request and prevent further participation in the request.

---

## 22.2 Request Cancellation

A customer may cancel a service request while it is still open and before a provider has been selected.

Cancellation may occur regardless of whether:

- providers have been notified;
- providers have submitted quotations; or
- the customer is waiting for additional quotations.

The customer shall not be required to provide a reason for cancellation.

---

## 22.3 Effects of Cancellation

When a request is cancelled:

- the request shall be marked as **Cancelled**;
- no further provider responses or quotations shall be accepted;
- existing service opportunities related to the request shall be closed; and
- the request shall no longer proceed through the provider selection process.

For the current prototype, providers shall not receive a separate cancellation notification.

---

## 22.4 Cancellation After Provider Selection

Once the customer selects a provider and the simplified service agreement is created, customer cancellation shall no longer be supported in the current prototype.

Any cancellation, withdrawal, dispute, or agreement termination functionality after provider selection is outside the scope of the current prototype.

# 23. Request and Service Status Management

## 23.1 Overview

The platform shall use defined statuses to represent the current stage of a service request and its progression through the service lifecycle.

Request and service statuses shall provide customers and providers with a clear indication of the current state of the service and determine which actions are available at each stage.

---

## 23.2 Request and Service Statuses

The platform shall use the following primary statuses:

- **Draft** — The customer has started creating a service request, but the request has not yet entered the refinement process.
- **Refinement in Progress** — The customer is providing information and the service requirements are being refined and structured.
- **Open / Awaiting Provider Responses** — The request has been finalized, providers have been identified and approached, and the platform is awaiting provider responses or quotations.
- **Provider Selected** — The customer has selected a provider, and the request is proceeding to the active service stage.
- **In Progress** — The selected provider is actively responsible for the service.
- **Completed by Provider** — The provider has marked the service as completed and is awaiting customer confirmation.
- **Completed** — The customer has confirmed completion of the service.
- **Cancelled** — The customer has cancelled the request before selecting a provider.

---

## 23.3 Status Lifecycle

A service request shall normally progress through the following lifecycle:

```text
Draft
  ↓
Refinement in Progress
  ↓
Open / Awaiting Provider Responses
  ↓
Provider Selected
  ↓
In Progress
  ↓
Completed by Provider
  ↓
Completed
```

The request may be cancelled before a provider is selected:
```text
Draft / Refinement in Progress / Open
                ↓
            Cancelled
```

Once a provider has been selected, the current prototype shall not support request cancellation.

## 23.4 Status Transitions

Status changes shall occur based on relevant user actions and platform events.

For example:

- starting the requirement refinement process moves a request from Draft to Refinement in Progress;
- finalizing the service request and approaching providers moves it to Open / Awaiting Provider Responses;
- selecting a provider moves the request to Provider Selected, followed by In Progress;
- the provider marking the service as complete moves it to Completed by Provider; and
- customer confirmation moves the service to Completed.

A cancelled request shall not continue through the normal request or service lifecycle.

## 23.5 Status Visibility

The current status of a request or service shall be visible to the relevant customer and provider.

Only users directly involved in a service request shall be able to view its detailed lifecycle status.

Status information shall also be used by the platform to control relevant actions and workflows. For example, providers may only submit quotations while a request is open, and customers may only confirm completion after the provider marks the service as completed.

# 24. Data Management and Storage

## 24.1 Overview

The platform shall use persistent storage for account, profile, service request, provider, quotation, service, review, notification, and related platform data.

Browser local storage shall be used only for temporary request creation and draft state where defined in this PRD.

---

## 24.2 Persistent Platform Data

Persistent platform data shall be stored using Supabase and shall include relevant information such as:

- user accounts and authentication;
- user profiles;
- provider skills, experience, availability, and service preferences;
- finalized service requests and structured requirements;
- provider recommendations and related request participation;
- quotations;
- service and lifecycle information;
- reviews and ratings;
- notifications; and
- uploaded request and provider experience media.

The specific database structure and implementation details are outside the scope of this PRD.

---

## 24.3 Local Draft Storage

Browser local storage shall be used to preserve a customer's active service request draft and incomplete request-refinement state.

This shall allow the customer to leave the platform and continue creating the request later without losing the information already provided.

For the current prototype, a customer may have only one active locally stored draft at a time.

---

## 24.4 Draft Deletion

Customers shall be able to delete their active draft when they no longer wish to continue creating the request.

Deleting the draft shall permanently remove the related locally stored information.

The deleted draft shall not be recoverable in the current prototype.

A customer may create a new draft after deleting the existing one.

---

## 24.5 Uploaded Media Storage

Media uploaded as part of a service request or provider experience information shall be stored persistently and associated with the relevant request or experience entry.

Request media may be made available to relevant providers when required to understand and respond to a service opportunity.

Provider experience images shall be available to customers as supporting information when reviewing a provider's professional experience.

---

## 24.6 Data Usage

Stored platform data shall be used only where relevant to support platform functionality.

For example:

- provider profile information may be used for provider evaluation and recommendations;
- request information may be used for provider retrieval and suitability evaluation;
- reviews and ratings may support future provider evaluation; and
- stored service information may support request and service lifecycle management.

Detailed technical data architecture, database design, and storage implementation are outside the scope of this PRD.

# 25. Non-Functional Requirements

## 25.1 Performance

The platform shall provide responsive interaction under normal expected usage.

Operations that may require additional processing time, including AI-assisted requirement refinement and provider evaluation, shall provide appropriate loading or progress feedback to the user.

Strict response-time targets are outside the scope of the current prototype.

---

## 25.2 Security and Authentication

User authentication and password management shall be handled through Supabase Auth.

Users shall only be able to access their own account information and data they are authorised to access.

Access to platform data shall be controlled according to the user's role and involvement in the relevant request or service.

---

## 25.3 Privacy and Data Access

Location information shall only be requested and used where required for platform functionality.

The platform shall request the user's permission before accessing browser-based location information.

Users shall only be able to access request, service, and other user information relevant to their authorised participation in the platform.

Private information shall not be accessible to unrelated users.

---

## 25.4 AI Reliability and Failure Handling

AI-assisted functionality shall support the platform's workflows but shall not silently proceed when required AI processing fails or produces incomplete results.

Customers shall be able to review relevant AI-generated request information before the request proceeds.

If an AI operation fails, the platform shall clearly inform the user and provide an appropriate option to retry or continue where supported.

Important service requirements and request information shall remain subject to customer confirmation.

---

## 25.5 Usability and Responsiveness

The platform shall provide a clear and understandable user experience across common desktop and mobile screen sizes.

Core workflows shall avoid unnecessary steps and complexity.

Important actions, status changes, loading states, and errors shall be clearly communicated to the relevant user.

---

## 25.6 Reliability and Data Integrity

Important platform actions and status changes shall be stored consistently.

A failed or incomplete operation shall not incorrectly change the lifecycle status of a service request or active service.

The platform shall provide appropriate feedback when an operation cannot be completed successfully.

# 26. Future Scope and Enhancements

The current platform represents an academic prototype focused primarily on the core provider matching and recommendation workflow. Many marketplace capabilities have intentionally been simplified, excluded, or deferred.

Potential future enhancements include:

- advanced provider matching and fallback recommendations;
- support for quotation editing, revisions, and negotiation;
- payment processing and transaction management;
- legally binding agreements and digital acceptance;
- cancellation, withdrawal, and agreement termination after provider selection;
- dispute resolution and conflict management;
- advanced service progress tracking;
- provider portfolio support and more advanced evaluation of professional evidence;
- multiple provider service areas and more advanced availability management;
- AI-assisted analysis of written reviews and provider feedback;
- advanced notification preferences and delivery channels;
- password recovery and additional account verification features;
- profile and account enhancements;
- advanced request and quotation management; and
- other marketplace, matching, and workflow capabilities required for a production-scale platform.

These enhancements are outside the scope of the current prototype and may be considered in future development based on product requirements and research findings.