# Frontend Architecture

> **Purpose:** This document defines the architecture and technology boundary for the future user-facing frontend of the AI Career Agent. It specifies how the frontend consumes the FastAPI backend, how API contracts are shared, and which responsibilities remain on the frontend versus backend.

Implementation details belong in the source code.

System-wide architecture belongs in `ARCHITECTURE.md`.

Implementation sequencing belongs in `IMPLEMENTATION_GUIDE.md`.

Project sequencing belongs in `ROADMAP.md`.

API contracts belong to the FastAPI/Pydantic backend schemas.

Database persistence belongs in `DATABASE_ARCHITECTURE.md` and `DATABASE_SCHEMA.md`.

Repository organization and governance standards belong in `REPOSITORY_STANDARD.md`.

---

# 1. Purpose and Scope

This document governs the future frontend architecture for the AI Career Agent.

Its purpose is to define the approved technology boundary and design approach for a user-facing frontend without changing the authoritative backend responsibilities already defined by the repository.

This document is a governance document for a future implementation stage. It does not authorize frontend implementation to begin immediately. The current backend milestones remain governed by `ROADMAP.md` and `PROJECT_STATUS.md`.

This architecture is intended to answer the following questions:

- What is the relationship between the FastAPI backend and the future frontend?
- Which responsibilities belong to the backend versus the frontend?
- How should the frontend consume backend JSON APIs?
- How should API contracts be shared between backend and frontend?
- Which user-experience technologies are appropriate for the project at this stage?

This document does not redefine backend domain logic, database design, or business rules. Those remain the responsibility of the FastAPI application and its domain services.

---

# 2. Architectural Decision

The future frontend shall be implemented as a separate React application using TypeScript and Vite.

The approved technology direction is:

- React
- TypeScript
- Vite
- shadcn/ui + Tailwind CSS
- TanStack Query
- React Router
- React Hook Form + Zod where forms require them
- OpenAPI-based TypeScript client generation for API contracts

This architecture reflects the repository's current backend-first design. The FastAPI backend remains the authoritative application backend, and the future frontend is intended to consume the backend's existing JSON APIs rather than duplicating backend business logic.

The frontend is a client layer for user interaction. It is not the source of truth for business rules, validation logic, or persistence.

The intended data flow is:

```text
FastAPI/Pydantic
        ↓
OpenAPI contract
        ↓
generated TypeScript API client/types
        ↓
TanStack Query
        ↓
React components
```

This approach minimizes frontend/backend integration friction and avoids manually duplicating backend API contracts.

---

# 3. Frontend/Backend Boundary

The relationship between the frontend and backend shall be strictly separated by responsibility.

## Backend responsibilities

The FastAPI backend remains responsible for:

- business logic
- domain rules
- validation at the service boundary
- API request and response contracts
- persistence and schema management
- job collection, intelligence, and recommendation logic
- database access and migration ownership
- API documentation and contract exposure

The backend is the authoritative implementation of the application's behavior.

## Frontend responsibilities

The future frontend is responsible for:

- user interaction and presentation
- client-side navigation
- rendering job information and dashboard summaries
- server-state handling for remote data
- local client-side form state and UX validation
- user-triggered actions that call backend endpoints

The frontend shall not duplicate backend business rules, service logic, or persistence rules.

## Established backend contracts

The existing FastAPI backend already exposes functional API contracts that the future frontend should consume. These include:

- `/api/v1/jobs`
- `/api/v1/dashboard/summary`
- `/health`

The current Search and Filtering milestone already provides a backend contract suitable for a future job discovery UI, including:

- pagination
- `q`
- `location`
- `employment_type`
- `profile_id`

These are the current observable backend inputs and outputs already implemented in the service and schema layers. The future frontend should consume these contracts directly rather than creating a separate source of truth.

---

# 4. Technology Stack

The approved future frontend stack is intentionally simple and aligned with the current repository architecture.

## Core frontend technologies

### React

React is the approved presentation layer for the future user-facing interface.

### TypeScript

TypeScript is the approved language for the frontend so that the API contract can be expressed and validated through generated types and client usage.

### Vite

Vite is the approved toolchain for frontend local development and build operations.

### Tailwind CSS and shadcn/ui

Tailwind CSS and shadcn/ui are approved for styling and component composition in the future frontend.

This choice is intended to support a clean UI layer without embedding backend logic in presentation components.

### TanStack Query

TanStack Query is the approved solution for server-state concerns, including:

- loading states
- caching
- pagination
- refetching
- query invalidation
- background synchronization
- error handling

This keeps backend data access separated from component implementation details.

### React Router

React Router is the approved mechanism for client-side route handling within the future frontend.

### React Hook Form + Zod

React Hook Form and Zod are approved for form state management and validation when the frontend introduces forms requiring structured input validation.

These tools are intended to support frontend interaction quality without becoming a second source of backend validation rules.

---

# 5. API Contract Strategy

The API contract strategy shall follow the repository's existing architecture: the backend defines the contract, and the frontend consumes it.

## Source of truth

The authoritative source of truth for API contracts remains the FastAPI backend and its Pydantic request/response schemas.

This includes the backend models and schemas already present in:

- `app/api/routers/`
- `app/schemas/`
- `app/models/`
- `app/main.py`

The repository already demonstrates a backend-first contract model through typed Pydantic response schemas such as the job browse response contract and the dashboard summary contract.

## Frontend consumption

The frontend must consume the existing JSON API rather than re-implementing the backend's contract shape in separate manual definitions.

The frontend should rely on generated types and API client methods derived from the backend's OpenAPI document instead of duplicating the same API data structures manually.

## Integration boundary

The frontend is a consumer of backend resources, not a parallel business layer.

This preserves the repository's separation of responsibilities and keeps the backend independently testable and runnable without the frontend.

---

# 6. OpenAPI and Generated TypeScript Client

The repository already uses FastAPI's OpenAPI generation as the contract boundary between backend and future client code.

The use of OpenAPI is a core architectural decision for the future frontend.

## Contract boundary

OpenAPI is the mechanism through which the FastAPI backend exposes its contract to clients.

The backend remains the source of truth. The generated TypeScript client exists to make that contract available to the frontend without manual duplication.

## TypeScript generation

The future frontend should use an OpenAPI-based TypeScript client generator to produce:

- API client methods
- request/response types
- shared contract structures

This is preferred over manually maintaining frontend models that mirror the backend schema.

## Important generator requirement

The repository and current research establish OpenAPI-based TypeScript client generation as the preferred integration strategy, but the exact generator package name is not frozen unless the repository or research explicitly settles it.

Therefore, the architectural requirement shall be described generically as:

"an OpenAPI-based TypeScript client generator"

The final generator package selection is deferred until the frontend implementation stage.

## Swagger and OpenAPI distinction

FastAPI Swagger/OpenAPI documentation is a developer/API discovery and verification surface.

It is not the intended end-user product UI.

The future frontend consumes the OpenAPI contract as a machine-readable API definition. The frontend is the user-facing product experience, while Swagger/OpenAPI remains a developer-facing tool for validation and inspection.

---

# 7. Server State and Data Fetching

The future frontend shall treat backend data as server state and use TanStack Query to manage it.

TanStack Query is the preferred solution for concerns such as:

- fetching job lists
- pagination state
- loading and error states
- background refetching
- cache invalidation
- dashboard summary data

This avoids ad hoc fetch logic distributed across components and centralizes the remote-data lifecycle in a predictable, testable way.

The frontend should not directly encode backend business rules into component logic. Instead, components should consume query results and render state, while the backend remains responsible for correctness and enforcement.

This architecture aligns with the repository's existing backend service pattern and reduces the risk of frontend-driven logic diverging from the API contract.

---

# 8. UI Component Architecture

The future frontend should follow a clear separation between presentational UI and data access.

## Presentation layer

React components shall render state, layout, and interaction affordances.

They should not contain backend business logic or directly manage persistence rules.

## Data access layer

Generated API client code and TanStack Query hooks shall provide data access and server interaction.

This ensures the frontend remains a consumer of backend capabilities rather than a duplicate implementation of domain logic.

## Component responsibilities

The frontend should organize components by responsibility, such as:

- job list views
- dashboard widgets
- profile selection or filters
- recommendation displays
- form components
- shared shell/layout components

The user-facing code should remain focused on interaction and display, not backend rule enforcement.

---

# 9. Routing

The future frontend shall use React Router to manage client-side routing.

Routing responsibilities should include:

- job browsing screens
- dashboard views
- profile-related screens if implemented later
- future saved-opportunity or preference flows

The frontend route structure is a product concern and should not be conflated with the backend's API route structure.

The existing backend endpoint structure, such as `/api/v1/jobs`, is not a frontend route map. It is an HTTP API contract.

---

# 10. Forms and Validation

When forms are introduced in the future frontend, React Hook Form and Zod are the approved pattern for client-side form handling and validation.

This approach supports UX validation and form ergonomics without creating a second system of business validation rules.

Important boundary:

- The frontend may validate input for the user experience.
- The backend remains the authoritative validator for domain logic and persisted data.
- The frontend must not replicate backend business rules as a substitute for API validation.

This preserves the repository requirement that the backend remains the source of truth for business behavior.

---

# 11. Authentication/API Boundary Considerations

The repository does not currently define a user authentication system, authorization model, or user session implementation.

This means that the frontend architecture must remain intentionally neutral regarding authentication until the project reaches an authorized implementation stage.

The architectural position is:

- the frontend may consume authenticated or unauthenticated API endpoints depending on future project requirements
- the backend governs authentication and authorization decisions
- the frontend is responsible only for presenting and calling those flows

No new authentication architecture is introduced by this document beyond this boundary statement.

---

# 12. Development and Deployment Boundary

The backend and future frontend are intended to remain separate deployment concerns.

The backend remains independently runnable, testable, and versioned as the application's core service.

The frontend is a client layer that will communicate with the backend through HTTP and the generated API contract.

This separation is important because it preserves the repository's modular architecture and keeps business logic independent from UI concerns.

The frontend should not be treated as a replacement for the backend or as a place to duplicate backend logic.

---

# 13. Repository Structure

The repository's current structure is backend-first and remains valid.

The following target structure describes the future architecture boundary without creating the frontend now:

```text
ai-career-agent/
├── app/                 # FastAPI backend
├── frontend/            # future React/Vite frontend
├── tests/
├── migrations/
├── docs/
├── knowledge/
├── .claude/
├── README.md
├── pyproject.toml
├── alembic.ini
├── AI_ENGINEERING_GUIDE.md
└── ...
```

The `frontend/` directory is a deferred architectural target only. It is not created as part of this governance document or this task.

This document intentionally does not introduce a frontend application implementation or infrastructure into the repository before the project reaches the approved implementation stage.

---

# 14. Integration Principles

The following principles govern the future frontend architecture.

1. The FastAPI backend remains authoritative for business logic.
2. The Pydantic response/request schemas remain authoritative for API contracts.
3. The frontend must not duplicate backend business rules.
4. The frontend consumes JSON API contracts from the backend.
5. OpenAPI is the contract boundary for frontend integration.
6. TypeScript types should be generated from the OpenAPI contract rather than manually duplicated wherever practical.
7. TanStack Query owns server-state concerns such as loading, caching, pagination, refetching, and errors.
8. React owns presentation and client interaction.
9. UI components should not directly contain backend business logic.
10. The frontend should remain replaceable without requiring a rewrite of backend domain logic.
11. The backend should remain independently testable and runnable without the frontend.
12. The project should avoid adding frontend infrastructure before the approved frontend stage is reached.

---

# 15. Explicit Non-Goals / Deferred Concerns

This document intentionally avoids specifying implementation details that are not supported by the repository or approved research.

The following concerns are explicitly deferred:

- frontend implementation has not begun and is not being created by this task
- database model changes for the frontend
- custom frontend API contracts separate from the backend
- backend business logic migration into the frontend
- authentication implementation details
- deployment platform decisions beyond the architecture boundary
- exact generator package selection for the TypeScript client
- detailed UI design specs or page-by-page implementation planning

This document is an architecture and governance boundary only. It does not become an implementation guide.

---

# 16. Relationship to Existing Architecture Documents

This document is aligned with the repository's existing governance hierarchy.

## Relationship to `ARCHITECTURE.md`

`ARCHITECTURE.md` defines the system-wide architecture. This document narrows that view to the future frontend boundary and identifies how the user-facing layer will integrate with the existing backend-first design.

## Relationship to `IMPLEMENTATION_GUIDE.md`

`IMPLEMENTATION_GUIDE.md` defines implementation execution order. This document does not replace that sequence. It clarifies the approved future frontend architecture after the backend has reached the appropriate milestone.

## Relationship to `ROADMAP.md`

`ROADMAP.md` defines project sequencing and milestone progression. This document does not alter the existing roadmap or milestone status. It simply establishes the architecture for the future frontend stage when that responsibility becomes active.

## Relationship to `REQUIREMENTS.md`

`REQUIREMENTS.md` defines functional and non-functional requirements at the system level. This document does not invent new product requirements. It translates the existing backend-first architecture into an approved frontend integration strategy.

## Relationship to `DATABASE_ARCHITECTURE.md` and `DATABASE_SCHEMA.md`

These documents remain authoritative for persistence and data modeling. This document does not alter those responsibilities or prescribe frontend-owned storage.

## Relationship to `REPOSITORY_STANDARD.md`

`REPOSITORY_STANDARD.md` governs repository organization and evolution. This document complies with that governance model by describing a future directory boundary without creating the frontend in the repository now.

## Relationship to FastAPI backend contracts

The backend API contracts are the source of truth for future frontend integration. The frontend does not define or duplicate the underlying business behavior. It consumes the existing contract and renders it for users.

---

# Final Governance Statement

The AI Career Agent remains a backend-led system. The future frontend is a user-facing client layer that consumes the FastAPI backend through JSON APIs, OpenAPI, and generated TypeScript client types.

This architecture is intentionally conservative:

- the backend remains authoritative
- the contracts remain backend-defined
- the frontend remains replaceable
- the interaction model stays modular and maintainable
- the UI is treated as a future layer, not a current implementation

The frontend architecture described here is a governance decision for the future user-experience layer and does not imply that frontend implementation has begun.
