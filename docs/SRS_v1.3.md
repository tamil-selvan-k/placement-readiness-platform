# AI Placement Readiness & Interview Platform

## Software Requirements Specification (SRS)

**Version:** 1.3\
**Status:** Updated Draft\
**Product type:** Multi-tenant AI-powered placement-readiness and
interview platform

------------------------------------------------------------------------

# 1. Introduction

## 1.1 Purpose

The platform evaluates and improves students' placement readiness
through structured AI-powered interviews. It enables trainers to manage
their assigned sessions and students, while Super Admin manages
institutions and institution-wide operations.

Students can independently create and attend interviews using their
available credits. Trainers can also create and assign interviews to
individual students or groups. Institution-assigned interviews are
institution-funded and do not consume students' self-service credits.

The platform evaluates:

-   Technical fundamentals and core concepts.
-   Practical technical knowledge.
-   Problem-solving and coding ability.
-   Projects, internships and work experience.
-   System-design and architectural understanding.
-   Behavioural competencies.
-   Communication ability.

It generates evidence-backed reports, scores, knowledge-gap analysis and
personalised learning recommendations.

## 1.2 Product objectives

1.  Conduct structured AI-powered interviews.
2.  Maintain consistent technical question coverage.
3.  Evaluate understanding rather than memorisation.
4.  Support bounded AI-generated questions and follow-ups.
5.  Integrate an external coding assessment platform.
6.  Evaluate technical and communication capabilities separately.
7.  Generate actionable performance reports.
8.  Support trainers working across multiple institutions.
9.  Support multiple trainers conducting different classes for different
    groups at the same time.
10. Track student progress across multiple interviews.
11. Provide institution-level management and reporting to Super Admin.
12. Improve placement readiness through personalised recommendations.

------------------------------------------------------------------------

# 2. User roles and access control

The platform has three primary roles:

1.  Super Admin
2.  Admin / Trainer
3.  Student

## 2.1 Super Admin

Super Admin has complete platform-level and institution-level access.

Responsibilities:

-   Create, update, suspend and manage trainers.
-   Create and manage institutions.
-   Associate trainers with institutions.
-   Manage institution memberships and student transfers.
-   Manage all students, groups and sessions.
-   View institution-wide information and reports.
-   View platform-wide and institution-level analytics.
-   Configure global interview settings.
-   Manage technical question banks.
-   Manage role-specific competency frameworks.
-   Configure evaluation rubrics and scoring weights.
-   Monitor platform usage and credit allocation.
-   Review and approve student requests to change institutions.
-   Review supporting evidence or documents for institution-transfer
    requests.
-   View and export all reports.
-   Manage platform-wide configurations.

**Institution-level management and reporting are Super Admin-only
capabilities.** Trainers must not access institution-wide dashboards,
institution-wide reports or institution administration functions.

## 2.2 Admin / Trainer

An Admin represents a trainer, not necessarily an employee of one
institution.

A trainer may work with multiple institutions and conduct multiple
sessions for different groups.

Responsibilities:

-   Create interview or training sessions for institutions they are
    authorised to work with.
-   Create and manage named groups within their authorised training
    sessions.
-   Generate temporary group-specific keys that support both first-time
    student registration and existing-student group joining.
-   Configure key validity and group access periods within their
    authority.
-   Extend or reduce authorised students' access periods, subject to
    scope and policy.
-   Associate sessions with an institution.
-   Manage students enrolled in their sessions.
-   Assign interviews individually or to groups.
-   Configure permitted interview settings.
-   Schedule and conduct classes or interviews.
-   Run multiple sessions concurrently where different trainers/groups
    are involved.
-   View individual student reports for students in their authorised
    sessions.
-   View group-level reports for their own groups.
-   Approve or reject additional student credit requests within their
    authority.
-   Allocate additional credits individually or to groups.
-   Bulk-import students into authorised sessions using CSV.
-   Monitor attendance, interview completion and student progress within
    their own scope.

Trainers must not:

-   View institution-wide reports.
-   Manage institution-wide settings.
-   Access groups or students outside their authorised sessions.
-   Approve institution transfers.
-   View another trainer's private session data unless explicitly
    granted access.

## 2.3 Student

Responsibilities:

-   Register using a valid trainer-generated key, which also
    automatically assigns the student to the key's associated group.
-   Use a valid group key to join an additional group after signing in,
    without creating a duplicate account.
-   View group memberships and their individual access-expiry dates.
-   Belong to only one institution at a time.
-   Attend trainer-assigned interviews.
-   Independently create and attend interviews using available credits.
-   Upload and manage resumes.
-   Select or confirm a target job role.
-   Optionally provide a target job description.
-   View available interview credits.
-   Request additional credits.
-   Request an institution change with supporting evidence, where
    necessary.
-   View interview history and reports.
-   Track technical and communication progress.
-   Access personalised improvement recommendations.
-   Download reports.

## 2.4 Permission matrix

  -----------------------------------------------------------------------
  Capability         Super Admin     Trainer              Student
  ------------------ --------------- -------------------- ---------------
  Manage trainers    All             No                   No

  Manage             All             No                   No
  institutions                                            

  Institution-wide   All             No                   No
  reports                                                 

  Associate trainers Yes             No                   No
  with institutions                                       

  Create sessions    Yes             Yes, authorised      Yes,
                                     institutions         self-service

  Generate group     Yes             Yes, authorised      No
  keys                               groups               

  Set signup access  Yes             Yes, within          No
  duration                           policy/scope         

  Modify access      Yes             Authorised students/ No
  periods                            groups only          

  Manage students    All             Assigned sessions    Own profile
                                     only                 

  Manage groups      All             Assigned groups      No

  Assign interviews  Yes             Yes                  No

  Create independent If enabled      Yes                  Yes
  interviews                                              

  Attend interviews  If enabled      If enabled           Yes

  Request credits    No              No                   Yes

  Approve credits    Yes             Yes, within          No
                                     authority            

  Approve            Yes             No                   No
  institution                                             
  transfer                                                

  View reports       All             Assigned scope       Own

  Export reports     All             Assigned scope       Own

  Global settings    Yes             No                   No
  -----------------------------------------------------------------------

All access must be determined by role, institution membership, session
association and explicit permissions.

------------------------------------------------------------------------

# 3. Institution, trainer and session management

## 3.1 Core business rules

-   Trainers are not permanently restricted to one institution.
-   A trainer can work with multiple institutions.
-   An institution can have multiple trainers.
-   A trainer can manage multiple sessions and groups.
-   A student can belong to only one institution at a time.
-   A student can participate in multiple sessions within their
    institution.
-   Students are mapped through institution membership and session
    enrolment, not permanently owned by a trainer.
-   Institution-wide management and reporting are reserved for Super
    Admin.
-   Trainers can access only their authorised sessions, groups and
    students.

## 3.2 Institution structure

An institution can have:

-   Multiple trainers.
-   Multiple student groups.
-   Multiple interview or training sessions.
-   Multiple student memberships.
-   Institution-specific sessions.
-   Institution-level analytics accessible only to Super Admin.

Multiple trainers may work within the same institution.

## 3.3 Concurrent sessions and classes

The platform must support multiple trainers conducting different classes
or interview sessions at the same time within one institution.

Example:

  ---------------------------------------------------------------------
  Institution   Session       Trainer       Group         Schedule
  ------------- ------------- ------------- ------------- -------------
  ABC           Full Stack    Trainer A     Group A       7 Nov, 10:00
  Engineering   Preparation                               
  College                                                 

  ABC           Java          Trainer B     Group B       7 Nov, 10:00
  Engineering   Preparation                               
  College                                                 

  ABC           Aptitude      Trainer C     Group C       7 Nov, 10:00
  Engineering   Preparation                               
  College                                                 
  ---------------------------------------------------------------------

Requirements:

-   Multiple sessions may run concurrently.
-   Each session must have its own trainer, group, schedule and
    configuration. Temporary group keys are managed separately from
    session scheduling and have an explicit association to the group
    they activate.
-   Students must be associated with the correct session.
-   One trainer's session state must not interfere with another
    trainer's session.
-   Session attendance, interviews, reports and credits must be tracked
    independently.
-   The system must prevent accidental assignment of a student to
    conflicting sessions where attendance is required at the same time.
-   Trainers must see only sessions and groups they are authorised to
    manage.
-   Super Admin can view the institution-wide schedule and reports.

The architecture must not assume one active class per institution.

## 3.4 Named groups, temporary group keys and access periods

### Group creation and identity

-   Trainers create groups within the training sessions they are
    authorised to manage.
-   Every group must have a trainer-provided name. The name is required
    and must be displayed consistently in dashboards, attendance,
    reports, exports and student views.
-   Group names must be unique within the relevant session. The same
    name may be reused in a different session or institution.
-   Each group is linked to its session, institution and responsible
    trainer(s).
-   A group represents the cohort of students attending that
    training/classroom session. The group record exists to identify and
    track that cohort and its membership; it must not be treated as an
    interview or a separate user account.
-   The system must retain group identity and membership history even
    after the group or session becomes inactive.

### Temporary group-key purpose

A trainer-generated key is associated with one specific group. It
supports both: 1. first-time student registration, and 2. adding an
already registered student to that group.

The key is not a general-purpose account credential and does not create
a new account for an existing student. It is used to validate the
student's registration/group-joining action and record the correct group
membership.

### Key creation and validity

1.  An authorised trainer creates a named group within an authorised
    session.
2.  The trainer generates a temporary key specifically for that group.
3.  The key is associated with the group, session, institution and
    issuing trainer.
4.  The key has a configurable validity period. The default may be one
    day, but Super Admin policy may permit another duration.
5.  Admin/Trainer users can configure or adjust the key's validity
    within their authorised scope; Super Admin can configure or override
    it globally.
6.  The key may have a configurable redemption limit and can be revoked
    before expiry.
7.  The key becomes invalid after its configured expiry or when revoked.
    Expiry prevents future registrations/group joins using that key
    only.
8.  Key expiry must not remove existing group memberships, terminate
    group access, or shorten any student's platform access entitlement.

### Student registration and automatic group assignment

-   **First-time student:** The student enters the temporary group key
    during registration. After successful validation and account
    creation, the system automatically creates the student's membership
    in the group linked to that key.
-   **Existing student:** The student signs in to their existing account
    and redeems the temporary key. After successful validation, the
    system adds the student to the key's group without creating a
    duplicate account.
-   The system must verify the student's institution eligibility and the
    trainer's authority over the group before creating membership.
-   A student may belong to no more than **three groups at the same
    time**. The limit must be enforced transactionally on the server,
    not only in the UI.
-   If the student already belongs to the maximum number of groups, the
    new membership must be rejected with a clear explanation. The system
    must not silently remove another membership.
-   Duplicate membership in the same group must be prevented.
-   A student may belong to groups across multiple sessions only where
    the institution and access rules permit it, while still respecting
    the three-group maximum.
-   The existing one-institution-at-a-time rule remains in force. A
    group key cannot be used to bypass institution-transfer approval.
-   Group membership must record the student, group, key redemption
    (where applicable), join timestamp, membership status and relevant
    access-period reference.

### Group access period and student access management

-   Each group has its own configurable access period, independent of
    the temporary key's validity period.
-   The group access period is configured by an authorised Admin/Trainer
    or Super Admin and has an explicit start date/time and end date/time
    or a configured duration.
-   The group access period may differ between groups, including groups
    created under the same trainer or institution.
-   Students who join a group receive access to that group's permitted
    learning/interview activities for the applicable group access
    period, subject to their account-level platform entitlement and role
    permissions.
-   The temporary key's expiry has no effect on the group access period.
    Students already assigned to the group continue to have group access
    until the group/student access period ends or is changed by an
    authorised administrator.
-   Admin/Trainer users may extend or reduce access for students and
    groups within their authorised scope. Super Admin may manage or
    override all group and student access periods.
-   The system must support both group-wide changes and individual
    student exceptions. A group-wide change must not erase the audit
    history of individual overrides.
-   When a group access period expires, access to that group's
    restricted activities and resources ends. The student's account and
    historical data remain available according to the student's separate
    account-level platform entitlement and applicable retention policy.
-   Where the business chooses to use the group access period as the
    student's overall platform access end date, the system must record
    that as an explicit account-entitlement change; it must not infer it
    merely from key expiry.
-   Access periods may be extended or reduced after creation. Changes
    take effect according to the configured effective time and must be
    auditable.
-   Record the original configured period, current effective period,
    actor, timestamp, reason, and whether the change was group-wide or
    student-specific.
-   Expired access must never delete accounts, group membership history,
    interviews, reports, credits or audit history.

### Separate concepts that must not be conflated

The system must store and enforce these as distinct lifecycle concepts:

1.  **Temporary group key validity:** how long the key can be used to
    register or join the associated group.
2.  **Group access period:** how long members can access that group's
    permitted activities and resources.
3.  **Student account/platform entitlement:** how long the student's
    account can access platform features generally.
4.  **Group membership:** the durable, auditable relationship between a
    student and a group, with active/inactive status and join/leave
    history.

Expiry or modification of one concept must not silently modify the
others. Any intentional cascading effect must be an explicit, authorised
and audited operation.

### Group membership management

-   Trainers or Super Admin can view and manage group members within
    their authority.
-   Trainers can remove or deactivate a student from a group within
    their scope; the system must retain historical membership records.
-   A student may leave a group only if the configured business rules
    permit it; leaving does not delete assessment history.
-   The system must prevent duplicate active memberships and enforce the
    maximum of three concurrent group memberships.
-   Session schedules, attendance, assignments, interview records and
    group reports must reference the correct group and session.
-   Group reports must use the group membership applicable at the time
    of the activity, so later transfers or removals do not rewrite
    historical cohort results.

## 3.5 Institution-level data isolation

Strict institution-level data isolation is mandatory.

-   Students belonging to one institution must not access another
    institution's restricted records.
-   Trainers must access only their authorised institutional sessions
    and students.
-   Cross-institution trainer access must be explicitly authorised.
-   Institution-specific reports must not expose another institution's
    student information.
-   API queries must enforce tenant boundaries.
-   Reports and exports must preserve access restrictions.
-   Institution-wide reports and management functions must be available
    only to Super Admin.

## 3.6 Student institution changes

A student can belong to only one institution at a time.

If a student needs to move to another institution:

1.  Student submits an institution-change request.
2.  Student provides the required reason and supporting
    evidence/documents.
3.  Super Admin reviews the request.
4.  Super Admin approves or rejects it.
5.  If approved, the student's institution membership is transferred.
6.  The transfer is recorded in an audit log.

Trainers cannot approve institution transfers.

Historical interview records must remain available according to
retention and access policies. A transfer must not expose the previous
institution's restricted data to the new institution or its trainers.

------------------------------------------------------------------------

# 4. Student onboarding and profile management

## 4.1 Registration

Students should be able to:

-   Register and log in.
-   Complete profile information.
-   Register using a valid temporary key for a specific group;
    successful registration automatically adds the student to that
    group.
-   Redeem a valid temporary group key while signed in to join another
    group without creating a duplicate account.
-   View each group's name, membership status and access period, plus
    the separate account-level platform entitlement.
-   View their institution association.
-   Request an institution change through the formal approval process.

## 4.2 Resume management

The platform checks whether the student already has a resume.

If a resume exists:

-   Reuse the existing resume.
-   Extract relevant information.
-   Allow the student to update it.

If no resume exists:

-   Request resume upload.
-   If the student has no resume, ask for the target job role directly.

## 4.3 Resume intelligence

Extract:

-   Programming languages.
-   Frameworks and libraries.
-   Databases.
-   Technical skills.
-   Projects.
-   Internship experience.
-   Work experience.
-   Education.
-   Achievements.
-   Technologies used.
-   Measurable accomplishments.
-   Technical and architectural claims.

Resume information should personalise interview questions and help
verify the candidate's actual understanding.

------------------------------------------------------------------------

# 5. Interview credits and usage management

## 5.1 Default student credits

Each student receives **5 self-service interview credits by default**.

The initial credit allowance must be configurable by Super Admin.

Students can independently create and attend interviews while they have
sufficient credits.

## 5.2 Credit deduction

One credit is deducted when the first interview question is successfully
delivered to the student.

The following must not consume a credit:

-   Opening the interview page.
-   Loading the editor.
-   Entering the waiting room.
-   Previewing interview settings.
-   Failing before the first question is delivered.

Credit deduction must be idempotent to prevent duplicate charges.

## 5.3 Trainer-assigned interviews are institution-funded

Interviews assigned by trainers to individual students or groups are
institution-funded.

-   Assigned interviews do not consume the student's five self-service
    credits.
-   The platform must distinguish self-service interviews from assigned
    interviews.
-   Funding source must be stored with each interview.
-   Assigned interview usage should be tracked for institutional
    reporting.
-   A student must not be charged a self-service credit for an
    institution-funded assignment.

## 5.4 Platform failure handling

Credits should be restored when an interview cannot proceed because of a
confirmed platform-side failure.

Examples:

-   Internal server failure.
-   Interview orchestration failure.
-   Platform-side AI integration failure.
-   Platform-side transcription failure that prevents the interview from
    continuing.

The system must distinguish platform failures from:

-   Student voluntarily leaving.
-   Student-side network disconnection.
-   Candidate abandoning the interview.
-   Normal interview completion.

Credit restoration must be recorded in an auditable transaction ledger.

## 5.5 Additional credit requests

Students can request additional self-service credits.

Workflow:

1.  Student views remaining credits.
2.  Student submits a credit request.
3.  Trainer receives the request.
4.  Trainer approves or rejects it within their authority.
5.  Approved credits are added to the student's balance.
6.  Student receives an updated balance.

Trainers should be able to:

-   Grant credits individually.
-   Grant credits to a group.
-   View credit usage.
-   View pending requests.
-   Review credit allocation history.

Super Admin retains complete credit management access.

## 5.6 Credit records

Maintain:

-   Initial credit allocation.
-   Used credits.
-   Available credits.
-   Additional credits.
-   Credit requests.
-   Approval/rejection history.
-   Restored credits.
-   Credit transaction timestamps.
-   Allocating trainer.
-   Interview funding source.

Every credit change must be auditable.

------------------------------------------------------------------------

# 6. Interview creation, assignment and configuration

## 6.1 Interview creation

Both students and trainers can create interviews, subject to their
permissions and funding rules.

**Student-created interviews:**

-   Self-service interviews.
-   Consume one student credit when the first question is successfully
    delivered.
-   Use the student's selected job role and available resume
    information.
-   Follow platform-defined interview configurations.

**Trainer-created interviews:**

-   Can be assigned to individual students or groups.
-   Are institution-funded when assigned as institutional assessments.
-   Can be scheduled.
-   Can use institution/session-specific configurations.
-   Must be associated with the trainer and relevant session.

## 6.2 Interview configuration

  Configuration             Default                     Customisable
  ------------------------- --------------------------- --------------
  Duration                  30 minutes                  Yes
  Target job role           Selected role               Yes
  Difficulty                Medium                      Yes
  Interview type            Technical + Communication   Yes
  Core-concept assessment   Enabled                     Yes
  Coding assessment         Enabled where applicable    Yes
  Follow-up limits          Platform-defined            Yes
  Question distribution     Role-specific template      Yes
  Assignment                Individual / Group          Yes
  Scheduling                Trainer-controlled          Yes

Interview configurations must be stored with each attempt so historical
reports preserve the original settings.

------------------------------------------------------------------------

# 7. Job description analysis and role calibration

## 7.1 Job description analysis

The platform should optionally accept a target job description.

Analyse:

-   Required technical skills.
-   Preferred technologies.
-   Experience requirements.
-   Role responsibilities.
-   Required competencies.
-   Expected seniority.
-   Important domain knowledge.

## 7.2 Role calibration

Generate a role-specific competency plan using:

-   Selected job role.
-   Job description.
-   Resume information.
-   Candidate experience.
-   Configured difficulty.
-   Relevant question-bank coverage.

Example: Full Stack Developer

-   JavaScript.
-   React.
-   Node.js.
-   Backend architecture.
-   Databases.
-   API design.
-   Coding and problem-solving.
-   Project understanding.

Role calibration must determine the interview plan without allowing the
AI to change the assigned role during the interview.

------------------------------------------------------------------------

# 8. AI interview pipeline

The interview uses two distinct question-generation mechanisms.

**A. Predefined questions**

-   Technical fundamentals.
-   Core concepts.
-   Role-specific questions.
-   Coding assessment selection.
-   Configured system-design questions.

**B. AI-generated questions**

-   Self-introduction follow-ups.
-   Project discussions.
-   Internship discussions.
-   Work experience discussions.
-   Behavioural questions.
-   Contextual follow-ups.

## 8.1 Self-introduction

-   Start with a predefined opening question.
-   Allow AI-generated follow-ups.
-   Explore relevant education and experience.
-   Identify technical claims for later evaluation.
-   Enforce a strict follow-up limit.

## 8.2 Project discussion

-   Analyse resume projects.
-   Generate questions based on project details.
-   Explore architecture and implementation.
-   Examine technology choices.
-   Evaluate individual contributions.
-   Discuss technical challenges.
-   Verify performance claims.
-   Allow contextual follow-ups with a strict limit.

## 8.3 Internship and experience discussion

If internship or work experience exists:

-   Explore responsibilities.
-   Evaluate technologies used.
-   Verify individual contributions.
-   Discuss challenges and solutions.
-   Evaluate practical experience.
-   Assess ownership and decision-making.
-   Allow limited AI-generated follow-ups.

If experience is unavailable, skip this section without penalising the
student.

## 8.4 Technical fundamentals and core concepts

Use predefined, role-specific question banks.

Evaluate actual understanding, not memorised definitions.

Question styles:

1.  Explain: Describe a concept in your own words.
2.  Compare: Differentiate related concepts.
3.  Apply: Explain where and why a concept is used.
4.  Scenario: Solve a real-world situation.
5.  Debug: Identify incorrect assumptions or implementation mistakes.
6.  Trade-offs: Discuss advantages, disadvantages and alternatives.

Example: Node.js

-   Explain the event loop.
-   How does asynchronous execution work?
-   What happens when CPU-intensive work blocks the event loop?
-   Compare worker threads and clustering.
-   How would you handle CPU-intensive workloads?

Example: Database systems

-   Explain indexing.
-   What happens when unnecessary indexes are created?
-   How would you diagnose slow queries?
-   Explain transaction isolation.
-   Discuss consistency and concurrency.

Each question should be associated with:

-   Question ID.
-   Technology.
-   Core concept.
-   Difficulty.
-   Expected answer criteria.
-   Evaluation rubric.
-   Common misconceptions.
-   Competency mapping.

## 8.5 Coding assessment

Coding questions and code execution are provided through the company's
existing internal coding platform.

Requirements:

-   Retrieve role-appropriate coding questions.
-   Display problem statements and constraints.
-   Provide supported programming languages.
-   Provide an integrated coding editor.
-   Submit code through the external API.
-   Execute code.
-   Evaluate test cases.
-   Return execution results.
-   Record coding performance.
-   Include coding evidence in the final report.

The coding platform remains independent.

## 8.6 System design

Initial release:

-   Ask predefined or controlled AI-generated system-design questions.
-   Evaluate architectural understanding.
-   Assess database selection.
-   Evaluate caching and scalability.
-   Assess API design.
-   Evaluate fault tolerance.
-   Assess trade-offs and reasoning.

Phase 2:

-   Introduce an interactive system-design canvas.
-   Display the canvas when a candidate needs to draw or design a
    system.
-   Allow components and connections to be created.
-   Evaluate architecture diagrams.
-   Allow candidates to explain design decisions.

## 8.7 Behavioural evaluation

Evaluate:

-   Ownership.
-   Collaboration.
-   Conflict resolution.
-   Decision-making.
-   Problem handling.
-   Situational reasoning.
-   STAR response structure.
-   Lessons learned.

Behavioural evaluation should be reported separately. Its contribution
to the overall score must be explicitly defined in the scoring rubric.

## 8.8 Final evaluation

Consolidate:

-   Technical fundamentals.
-   Core concepts.
-   Practical technical knowledge.
-   Coding results.
-   Projects and internships.
-   System design.
-   Behavioural assessment.
-   Communication.

Generate the final evidence-backed report.

------------------------------------------------------------------------

# 9. Adaptive questioning and multi-turn memory

## 9.1 Adaptive questioning

The AI should adapt question difficulty and follow-up depth based on
candidate responses.

Examples:

-   Strong answer: Ask a more challenging follow-up.
-   Partially correct answer: Probe the missing concept.
-   Incorrect answer: Ask a clarifying or diagnostic question.
-   Unclear answer: Request an explanation or example.

Adaptive questioning must not remove mandatory question coverage.

## 9.2 Multi-turn memory

The AI should remember relevant information from earlier interview
turns.

Example:

Candidate: "I implemented Redis caching in my project."

Later follow-ups:

-   Why did you choose Redis?
-   How did you manage cache invalidation?
-   What happened when Redis became unavailable?

Maintain:

-   Candidate claims.
-   Previous answers.
-   Relevant technical details.
-   Unresolved questions.
-   Previously identified misconceptions.
-   Project and internship context.
-   Relevant follow-up history.

## 9.3 Strict interview direction control

The AI must never independently control the overall interview plan.

The backend maintains the authoritative interview state.

Before the interview:

-   Generate a fixed interview plan.
-   Define mandatory questions.
-   Define section durations.
-   Define question priorities.
-   Define follow-up limits.

During the interview:

1.  Ask the current planned question.
2.  Receive the response.
3.  Evaluate the response.
4.  Generate a permitted follow-up if appropriate.
5.  Enforce the follow-up limit.
6.  Advance to the next mandatory question.

The AI must not spend the remaining interview time exploring unrelated
topics.

Example: Full Stack Developer

Mandatory sections:

-   Introduction.
-   Project discussion.
-   JavaScript.
-   React.
-   Node.js.
-   Database concepts.
-   Coding.
-   Final evaluation.

If the student starts discussing DevOps, the AI can briefly acknowledge
it but must return to the assigned Full Stack interview.

Backend state must include:

-   Current section.
-   Current question ID.
-   Mandatory questions remaining.
-   Follow-ups used.
-   Remaining time.
-   Section time allocation.
-   Candidate responses.
-   Coding status.
-   Evaluation status.
-   Interview completion status.

The LLM may control conversational wording, but it must not own the
authoritative interview state.

------------------------------------------------------------------------

# 10. External coding platform integration

## 10.1 Integration architecture

The company's internal coding platform remains an independent
application.

It retains:

-   Its own frontend.
-   Its own backend.
-   Its own database.
-   Its own question management.
-   Its own code execution infrastructure.

The placement platform integrates through an API.

## 10.2 Required operations

Question retrieval:

-   Target role.
-   Difficulty.
-   Category.
-   Problem ID.
-   Problem statement.
-   Constraints.
-   Sample inputs and outputs.
-   Supported languages.
-   Starter code, if available.

Code execution:

-   Interview session ID.
-   Problem ID.
-   Programming language.
-   Source code.
-   Execution status.
-   Compilation errors.
-   Passed test cases.
-   Total test cases.
-   Runtime.
-   Memory usage.
-   Evaluation result.

The exact integration contract will follow the internal coding
platform's available API. The integration layer should support a single
combined endpoint if that is the provider's chosen contract.

## 10.3 Coding evaluation rules

Evaluate:

-   Correctness.
-   Test-case performance.
-   Edge-case handling.
-   Problem decomposition.
-   Time complexity.
-   Space complexity.
-   Code clarity.
-   Problem-solving approach.
-   Ability to explain implementation decisions.

Actual execution results are authoritative for test-case correctness.

AI must not override execution results.

Hidden test cases must never be exposed to the student.

Code-editing history can only be evaluated if the external provider
exposes appropriate events or snapshots. Final submission data alone
cannot establish how the candidate developed the solution.

------------------------------------------------------------------------

# 11. Interview scoring and evaluation

## 11.1 Overall score formula

Communication has a low weight in the final placement-readiness score.

**Overall Readiness Score = (Technical Readiness × 0.98) +
(Communication Score × 0.02)**

Example:

-   Technical Readiness: 80
-   Communication: 90

Overall Score:

(80 × 0.98) + (90 × 0.02) = 80.2

Communication must also be displayed separately.

## 11.2 Technical readiness components

The technical readiness component may combine:

-   Fundamentals and core-concept understanding.
-   Practical technical knowledge.
-   Coding and problem-solving.
-   Project and internship understanding.
-   System-design competency, where assessed.
-   Role-specific technical competency.

Internal component weights must be defined in role-specific evaluation
rubrics and total 100%.

## 11.3 Communication evaluation

Evaluate:

-   Clarity.
-   Relevance.
-   Structured explanations.
-   Technical articulation.
-   Fluency and comprehensibility.

Communication contributes 2% to the overall score.

## 11.4 Behavioural evaluation

Report behavioural competency separately.

Its contribution to the final score must be explicitly defined in the
scoring rubric rather than allowing the LLM to introduce an arbitrary
weight.

## 11.5 Evidence-backed scoring

Every important score must be supported by evidence.

Evidence sources:

-   Question IDs.
-   Candidate responses.
-   Transcript excerpts.
-   Interview timestamps.
-   Expected answer criteria.
-   Coding submission IDs.
-   Execution results.
-   Test-case summaries.
-   System-design artefacts, when available.

If sufficient evidence is unavailable, mark a competency as
insufficiently assessed instead of inventing a score.

Scoring rubrics must be versioned to preserve historical consistency.

------------------------------------------------------------------------

# 12. Speech feedback

The platform should generate separate speech and communication feedback.

Possible metrics:

-   Speaking rate.
-   Long pauses.
-   Filler words.
-   Response clarity.
-   Speech-to-text completeness.
-   Answer relevance.

Speech feedback should be presented as coaching guidance.

Accent, voice pitch and speaking style must not be treated as proxies
for technical ability.

------------------------------------------------------------------------

# 13. Proctoring and interview integrity

## 13.1 Initial release

No webcam monitoring, screen recording, video recording or
image-processing-based proctoring in the initial release.

Only lightweight session-integrity events should be monitored:

-   Tab switching.
-   Browser visibility changes.
-   Fullscreen exits.
-   Copy/paste events.
-   Suspicious session events.
-   Interview interruption and reconnection.

## 13.2 Proctoring rules

-   Inform students about monitored events.
-   Record timestamps.
-   Associate events with interview sessions.
-   Display event summaries only to authorised users.
-   Do not automatically classify a student as cheating based on one
    event.
-   Use event information as contextual evidence only.

## 13.3 Future extension

Phase 2 or later:

-   Optional webcam monitoring.
-   Optional screen monitoring.
-   Explicit student consent.
-   Institution-level controls.
-   Clear retention and privacy policies.

These features are not part of the initial implementation.

------------------------------------------------------------------------

# 14. Reports and downloads

## 14.1 Individual student report

Include:

-   Student information.
-   Institution and session references, where applicable.
-   Interview information.
-   Target job role.
-   Overall readiness score.
-   Technical readiness score.
-   Communication score.
-   Technology-wise breakdown.
-   Core-concept evaluation.
-   Coding performance.
-   Project and internship evaluation.
-   System-design evaluation, where applicable.
-   Behavioural assessment.
-   Strengths.
-   Weaknesses.
-   Knowledge gaps.
-   Evidence references.
-   Improvement recommendations.
-   Recommended learning resources.
-   Speech feedback.
-   Interview date and duration.

## 14.2 Downloadable reports

Preferred format: Excel (.xlsx).

Suggested Excel sheets:

1.  Overall Summary.
2.  Student-wise Scores.
3.  Technology-wise Breakdown.
4.  Core Concept Assessment.
5.  Coding Assessment.
6.  Communication Assessment.
7.  Project and Internship Evaluation.
8.  Behavioural Assessment.
9.  Knowledge Gaps.
10. Improvement Recommendations.

Also support:

-   PDF individual reports.
-   Downloadable interview summaries.
-   Downloadable group reports.

## 14.3 Group reports

Trainers can view reports only for their authorised groups.

Include:

-   Group average technical readiness.
-   Group average communication score.
-   Technology-wise averages.
-   Strongest and weakest competencies.
-   Student-wise comparison.
-   Students requiring improvement.
-   Interview completion statistics.
-   Progress across multiple assessments.

Institution-wide aggregated reports are reserved for Super Admin.

------------------------------------------------------------------------

# 15. Dashboards

## 15.1 Super Admin dashboard

Display:

-   Total trainers.
-   Total institutions.
-   Total students.
-   Total groups.
-   Total interview sessions.
-   Completed and pending interviews.
-   Institution-wise performance.
-   Platform-wide performance.
-   Institution-wide schedules.
-   Credit usage.
-   Trainer activity.
-   Institution-level analytics.
-   Exportable institution and platform reports.
-   Pending institution-transfer requests.

## 15.2 Trainer dashboard

Display:

-   Associated institutions.
-   Own active sessions.
-   Own student groups.
-   Total students in authorised sessions.
-   Upcoming classes and interviews.
-   Completed interviews.
-   Pending interviews.
-   Credit requests.
-   Individual performance.
-   Own group performance.
-   Students requiring attention.

The trainer dashboard must not contain institution-wide management or
institution-wide reports.

## 15.3 Student dashboard

Display:

-   Profile completion.
-   Institution association.
-   Resume status.
-   Target job role.
-   Available self-service credits.
-   Upcoming assigned interviews.
-   Self-service interview creation.
-   Interview history.
-   Latest report.
-   Technical readiness trends.
-   Communication progress.
-   Knowledge gaps.
-   Recommended learning resources.
-   Credit requests and their status.

------------------------------------------------------------------------

# 16. Bulk onboarding and interview assignment

## 16.1 Bulk student onboarding

Trainers should be able to import students into authorised sessions
using CSV.

Requirements:

-   Upload CSV.
-   Validate required columns.
-   Detect duplicate records.
-   Preview student information.
-   Associate students with the correct institution and group.
-   Generate invitations or joining instructions.
-   Display import success and failure summaries.

Bulk onboarding must not bypass the one-institution-per-student rule.

## 16.2 Interview assignment

Trainers should be able to:

-   Assign interviews individually.
-   Assign interviews to entire groups.
-   Schedule interviews.
-   Select target job roles.
-   Configure difficulty.
-   Select assessment categories.
-   Set interview duration.
-   Monitor assignment status.
-   View completion status.
-   Export assignment results.

Assigned interviews must be institution-funded and must not consume
student self-service credits.

------------------------------------------------------------------------

# 17. Personalised learning and improvement

After each interview, identify specific areas requiring improvement.

For every identified gap:

-   Identify the weak concept.
-   Explain why it was marked weak.
-   Reference the candidate's answer.
-   Recommend learning material.
-   Recommend relevant practice questions.
-   Suggest a suitable next assessment.

Track whether the student improves in previously weak areas.

Recommendations should be relevant to the target role and actual
assessment evidence.

------------------------------------------------------------------------

# 18. Technology architecture

## 18.1 Technology stack

  -----------------------------------------------------------------------
  Component               Technology              Responsibility
  ----------------------- ----------------------- -----------------------
  Frontend                Next.js / React         Platform interfaces

  Backend                 Python + FastAPI        APIs and interview
                                                  orchestration

  Transcription           Whisper                 Speech-to-text
                          (openai/whisper-large-v3)

  LLM                     DeepSeek V4.1 Flash     Question generation,
                                                  follow-ups and
                                                  evaluation

  Database                PostgreSQL              Structured application
                                                  records

  Vector storage          pgvector                Semantic retrieval

  Cache                   Redis                   Active interview state
                                                  and timers

  Coding execution        External company coding Question retrieval and
                          platform                code evaluation
  -----------------------------------------------------------------------

## 18.2 PostgreSQL

Store:

-   Users and roles.
-   Trainers.
-   Institutions.
-   Trainer-institution associations.
-   Institution memberships.
-   Student profiles.
-   Groups.
-   Group memberships.
-   Temporary group keys and redemptions.
-   Group access periods and student account entitlements.
-   Sessions and schedules.
-   Interview assignments.
-   Credit accounts and transactions.
-   Credit requests.
-   Resumes and extracted information.
-   Job descriptions.
-   Competency frameworks.
-   Question banks.
-   Interview configurations.
-   Interview attempts and answers.
-   Coding submissions and results.
-   Evaluation results.
-   Reports.
-   Institution-transfer requests and decisions.
-   Audit logs.

## 18.3 pgvector

Use vector search for:

-   Resume and project context retrieval.
-   Relevant technical question retrieval.
-   Semantic matching against competencies.
-   Learning resource retrieval.
-   Relevant multi-turn interview context.

## 18.4 Redis

Use for:

-   Active interview state.
-   Interview timers.
-   Temporary session data.
-   Real-time coordination.
-   Frequently accessed cache data.

PostgreSQL remains the durable source of truth for interview state and
results. Redis must not be the only place where interview progress is
stored.

## 18.5 AI responsibilities

Whisper (openai/whisper-large-v3):

-   Transcribe candidate speech.
-   Provide transcription for evaluation.
-   Support voice-based interview interaction.

DeepSeek V4.1 Flash:

-   Generate contextual questions.
-   Generate controlled follow-ups.
-   Analyse candidate responses.
-   Evaluate technical understanding.
-   Evaluate communication.
-   Generate improvement recommendations.
-   Generate report summaries.

The backend orchestrator controls:

-   Interview state.
-   Mandatory questions.
-   Follow-up limits.
-   Interview timing.
-   Section transitions.
-   Credit consumption.
-   Interview funding source.
-   Interview completion.

------------------------------------------------------------------------

# 19. Suggested database entities

The following entities should be considered during detailed database
design:

1.  User
2.  Role
3.  TrainerProfile
4.  StudentProfile
5.  Institution
6.  TrainerInstitution
7.  InstitutionMembership
8.  InstitutionTransferRequest
9.  StudentGroup
10. GroupMembership
11. TrainingSession
12. SessionTrainer
13. SessionGroup
14. SessionEnrollment
15. SessionSchedule
16. JoiningCode
17. InterviewAssignment
18. InterviewConfiguration
19. CreditAccount
20. CreditTransaction
21. CreditRequest
22. Resume
23. ExtractedSkill
24. JobDescription
25. CompetencyFramework
26. QuestionBank
27. Question
28. QuestionConcept
29. InterviewAttempt
30. InterviewStage
31. InterviewQuestion
32. CandidateResponse
33. FollowUpRecord
34. CodingAssessment
35. CodingSubmission
36. CodingExecutionResult
37. SystemDesignAssessment
38. BehaviouralAssessment
39. EvaluationRubric
40. EvaluationResult
41. EvidenceRecord
42. SpeechFeedback
43. ProctoringEvent
44. LearningResource
45. Recommendation
46. InterviewReport
47. AuditLog

The final schema must preserve tenant boundaries, concurrent session
relationships and historical interview records.

## 19.1 Database design and normalization requirements

The database must use a relational design that is normalized to **Third
Normal Form (3NF)** for transactional/core business data. The SRS
defines these requirements; detailed physical tables, columns, indexes
and migrations belong in the technical design phase.

-   Avoid repeating groups, multi-value columns and comma-separated
    identifiers.
-   Each entity must have a stable primary key.
-   Every non-key attribute must depend on the key, the whole key and
    nothing but the key.
-   Separate independently managed concepts into their own entities (for
    example: users, role assignments, trainer profiles, institutions,
    trainer-institution associations, student institution memberships,
    signup keys, key redemptions, access entitlements, sessions, groups
    and session enrolments).
-   Model many-to-many relationships through junction/association
    entities.
-   Do not duplicate institution, trainer, student or session
    descriptive data across unrelated records; use foreign keys and
    retrieve related details through joins or service-layer queries.
-   Store time-limited access in a dedicated entitlement/access-grant
    concept rather than embedding expiry fields redundantly in multiple
    profile/session records.
-   Store temporary group-key configuration separately from each key
    redemption, group membership, group access period and student
    account entitlement. A key redemption records the registration or
    group-join event; key expiry must not control ongoing access.
-   Store credit transactions, interview attempts, evaluations and audit
    events as independently identifiable records.
-   Use foreign keys, unique constraints, check constraints and
    transactions to enforce integrity.
-   Enforce the maximum of three concurrent group memberships per
    student through a transaction-safe application/database mechanism;
    do not rely on a simple UI validation or an unsafe count-then-insert
    sequence.
-   Enforce uniqueness of a group's name within its session and prevent
    duplicate active student-group memberships.
-   Use explicit status fields and timestamps for lifecycle management;
    avoid encoding business state in loosely interpreted text fields.
-   Preserve historical records when memberships, keys, access
    entitlements or trainer associations change.
-   Use JSON only for genuinely variable/unstructured payloads (for
    example, raw provider responses or versioned configuration
    snapshots), not as a substitute for relational modelling of core
    entities.
-   Apply tenant-aware constraints and query filters so a trainer cannot
    cross institution boundaries through an indirect relationship.
-   Keep modules loosely coupled: authentication/identity, institutions
    and memberships, signup/access management, sessions and enrolments,
    credits, interview orchestration, coding integration, evaluation and
    reporting should interact through clear service/API boundaries.
-   A module must not directly depend on another module's internal
    implementation. Shared identifiers and stable contracts are
    permitted; cross-module business operations should be handled
    through application services/events.
-   Avoid circular foreign-key dependencies and circular service
    dependencies.
-   Use database transactions for operations that must be atomic,
    including temporary group-key redemption plus account creation and
    group membership, enforcement of the three-group maximum, credit
    deduction, and institution transfer.
-   Add indexes for foreign keys and common filters, including
    institution, trainer, student, session, entitlement status/expiry
    and interview attempt identifiers.
-   Enforce uniqueness and idempotency for signup-key redemption where
    required, access changes, credit transactions and external coding
    submissions.

### Conceptual data areas

The detailed schema should consider separate entities for:

-   Identity and access: User, Role, UserRole, TrainerProfile,
    StudentProfile.
-   Institution relationships: Institution, TrainerInstitution,
    InstitutionMembership, InstitutionTransferRequest.
-   Signup and access: TemporaryGroupKey, GroupKeyRedemption,
    GroupMembership, GroupAccessPeriod, StudentAccessEntitlement,
    AccessPeriodChange.
-   Learning operations: StudentGroup, GroupMembership, TrainingSession,
    SessionTrainer, SessionGroup, SessionEnrollment, SessionSchedule.
-   Credits and assessments: CreditAccount, CreditTransaction,
    CreditRequest, InterviewAssignment, InterviewAttempt and
    assessment/evaluation records.
-   Audit and reporting: AuditLog, ReportSnapshot and export records
    where required.

The conceptual list is not a mandate to create one table for every noun.
The final schema must avoid both under-normalisation and unnecessary
fragmentation, and should be validated against 3NF during detailed
design.

------------------------------------------------------------------------

# 20. Functional requirements

  ---------------------------------------------------------------------
  ID                                 Requirement
  ---------------------------------- ----------------------------------
  FR-001                             Support Super Admin, Trainer and
                                     Student roles.

  FR-002                             Trainers can associate with
                                     multiple institutions.

  FR-003                             Institutions can have multiple
                                     trainers and groups.

  FR-004                             Multiple trainers can conduct
                                     different sessions concurrently
                                     within one institution.

  FR-005                             Each session maintains independent
                                     trainer, group, schedule,
                                     enrolment and interview state.

  FR-006                             Trainers can create named groups
                                     within authorised sessions.

  FR-007                             Every group must have a required,
                                     user-defined name, unique within
                                     its session.

  FR-008                             A temporary group key supports
                                     first-time registration and
                                     existing-student group joining.

  FR-009                             First-time registration with a
                                     valid group key automatically
                                     creates the account and group
                                     membership.

  FR-010                             Existing students can redeem a
                                     valid group key without creating
                                     duplicate accounts.

  FR-011                             Temporary key validity is
                                     configurable and independent of
                                     group/student access periods.

  FR-012                             Each group has its own
                                     configurable access period.

  FR-013                             Authorised Admin/Trainer users and
                                     Super Admin can extend or reduce
                                     group/student access periods.

  FR-014                             A student may have no more than
                                     three concurrent group
                                     memberships.

  FR-015                             Group-limit and
                                     duplicate-membership checks are
                                     enforced transactionally.

  FR-008                             A student can belong to only one
                                     institution at a time.

  FR-009                             Institution changes require Super
                                     Admin approval and supporting
                                     evidence/documents.

  FR-010                             Institution-level data isolation
                                     must be enforced.

  FR-011                             Institution-wide reports and
                                     management are Super Admin-only.

  FR-012                             Trainers can view only their
                                     authorised sessions, groups and
                                     students.

  FR-013                             Students receive five default
                                     self-service interview credits.

  FR-014                             One credit is deducted after
                                     successful delivery of the first
                                     question in a self-service
                                     interview.

  FR-015                             Platform-side failures support
                                     credit restoration.

  FR-016                             Trainer-assigned interviews are
                                     institution-funded and do not
                                     consume student credits.

  FR-017                             Students can request additional
                                     credits.

  FR-018                             Trainers can allocate credits
                                     individually or to groups within
                                     their authority.

  FR-019                             Students can independently create
                                     interviews using available
                                     credits.

  FR-020                             Trainers can create and assign
                                     interviews individually or by
                                     group.

  FR-021                             Interview duration defaults to 30
                                     minutes and is configurable.

  FR-022                             Support resume-based interview
                                     personalisation.

  FR-023                             Support job description analysis.

  FR-024                             Support role calibration.

  FR-025                             Use predefined technical question
                                     banks.

  FR-026                             Evaluate technical fundamentals
                                     and core concepts.

  FR-027                             Generate contextual AI follow-up
                                     questions.

  FR-028                             Enforce configurable follow-up
                                     limits.

  FR-029                             Maintain mandatory question
                                     coverage through backend
                                     orchestration.

  FR-030                             Support multi-turn interview
                                     memory.

  FR-031                             Adapt question difficulty within
                                     the assigned interview plan.

  FR-032                             Integrate with the external coding
                                     platform.

  FR-033                             Support live coding assessment.

  FR-034                             Support system-design questions in
                                     Phase 1.

  FR-035                             Introduce interactive
                                     system-design canvas in Phase 2.

  FR-036                             Evaluate behavioural competencies.

  FR-037                             Communication contributes 2% to
                                     overall readiness.

  FR-038                             Technical readiness contributes
                                     98% to overall readiness.

  FR-039                             Scores must be supported by
                                     evidence.

  FR-040                             Generate speech feedback.

  FR-041                             Initial proctoring monitors
                                     lightweight session events only.

  FR-042                             Initial release does not use
                                     webcam or screen recording.

  FR-043                             Generate individual interview
                                     reports.

  FR-044                             Generate group analytics within
                                     trainer permissions.

  FR-045                             Generate institution-wide
                                     analytics for Super Admin.

  FR-046                             Support Excel report downloads.

  FR-047                             Support PDF report downloads.

  FR-048                             Students can view historical
                                     interview performance.

  FR-049                             Generate personalised learning
                                     recommendations.

  FR-050                             Support CSV bulk onboarding.

  FR-051                             Trainers can schedule and monitor
                                     interviews.

  FR-052                             Support concurrent sessions
                                     without cross-session state
                                     interference.
  ---------------------------------------------------------------------

------------------------------------------------------------------------

# 21. Non-functional requirements

## Security

-   Role-based access control.
-   Institution-level data isolation.
-   Secure authentication.
-   Secure resume storage.
-   Protected external API credentials.
-   Audit logging.
-   Secure report access.
-   Tenant-aware database queries.

## Performance

-   Low-latency interview responses.
-   Reliable transcription.
-   Efficient report generation.
-   Responsive dashboards.
-   Efficient vector retrieval.
-   Support concurrent classes and interviews.

## Reliability

-   Interview state persistence.
-   Network interruption handling.
-   Reconnection support.
-   Duplicate submission prevention.
-   Idempotent credit transactions.
-   AI failure handling.
-   Transcription failure handling.
-   Coding execution timeout handling.
-   Isolation between concurrent sessions.

## Scalability

-   Support concurrent interviews.
-   Support multiple institutions.
-   Support multiple trainers per institution.
-   Support trainers across multiple institutions.
-   Support multiple simultaneous sessions within one institution.
-   Scale interview processing independently when required.

## Privacy

-   Clear interview consent.
-   Configurable transcript retention.
-   Secure resume and report access.
-   No webcam or screen recording in the initial release.
-   Transparent proctoring event disclosures.
-   Controlled institution-transfer records.

## User experience and visual design

-   The product must have a polished, premium, modern SaaS interface
    rather than a generic admin template.
-   Use a consistent design system for typography, spacing, colour,
    elevation, borders, icons, buttons, forms, tables, charts and status
    indicators.
-   Prioritise clear information hierarchy, uncluttered layouts,
    purposeful whitespace and readable data visualisations.
-   Dashboards must be role-specific: Super Admin, Trainer/Admin and
    Student must see only the actions and information relevant to their
    permissions.
-   Provide a cohesive responsive experience across desktop, tablet and
    mobile.
-   Interview screens must prioritise focus, readability and
    low-distraction interaction; administrative screens may use denser
    data layouts where appropriate.
-   Provide clear loading, empty, success, validation, error,
    offline/reconnection and expired-access states.
-   Signup and onboarding must clearly explain the signup-key purpose,
    access duration and expiry date before or immediately after account
    creation.
-   Temporary-key expiry, group-access expiry and student
    account-entitlement expiry must be displayed as separate statuses to
    students and authorised administrators; changes must be reflected
    without requiring account recreation.
-   Use accessible colour contrast, keyboard navigation, visible focus
    states, semantic controls and screen-reader-friendly labels.
-   Follow WCAG 2.1 AA as the target accessibility baseline.
-   Avoid decorative motion that interferes with interview focus;
    animations must be subtle, purposeful and respect reduced-motion
    preferences.
-   Use consistent terminology: "temporary group key" for first-time
    registration or joining its associated group; "group access period"
    for access to that group's activities; and "student account
    entitlement" for general platform access. Do not imply that key
    expiry ends an existing student's access.

## Maintainability

-   Modular backend architecture.
-   Versioned evaluation rubrics.
-   Versioned question banks.
-   Versioned interview configurations.
-   External coding platform adapter.
-   Structured audit logs.

------------------------------------------------------------------------

# 22. Development phases

## Phase 1 --- Core platform

-   Super Admin, Trainer and Student roles.
-   Institution and trainer associations.
-   Multiple concurrent sessions and classes.
-   Named groups within training sessions.
-   Temporary group keys for first-time registration and
    existing-student group joining.
-   Independent key-validity, group-access and student-account
    entitlement periods.
-   Server-enforced maximum of three concurrent groups per student.
-   Institution-level data isolation.
-   One-institution-per-student rule.
-   Institution-transfer approval workflow.
-   Student onboarding.
-   Resume processing.
-   Student credit management.
-   Institution-funded assigned interviews.
-   Student-created self-service interviews.
-   Interview configuration.
-   AI interview orchestration.
-   Predefined technical question bank.
-   Core-concept evaluation.
-   Bounded AI follow-ups.
-   Multi-turn memory.
-   Job description analysis.
-   Role calibration.
-   Live coding integration.
-   System-design questions without interactive canvas.
-   Behavioural evaluation.
-   Technical and communication scoring.
-   Evidence-backed reports.
-   Speech feedback.
-   Lightweight proctoring events.
-   Super Admin institution dashboard.
-   Trainer session/group dashboard.
-   Student dashboard.
-   Bulk onboarding.
-   Interview assignment and scheduling.
-   Excel and PDF exports.

## Phase 2 --- Advanced assessment

-   Interactive system-design canvas.
-   Candidate architecture diagrams.
-   Diagram-based evaluation.
-   Advanced student progress tracking.
-   Advanced learning recommendations.
-   Optional shareable reports.
-   Optional webcam/screen monitoring with explicit consent and
    institution controls.

## Phase 3 --- Advanced placement intelligence

-   Advanced skill-gap analysis.
-   Longitudinal competency tracking.
-   Placement-readiness predictions.
-   Advanced system-design assessments.
-   Expanded role-specific assessment frameworks.
-   Advanced institution benchmarking for Super Admin.

------------------------------------------------------------------------

# 23. Core business rules

1.  The backend, not the LLM, controls the interview plan.
2.  Mandatory questions must not be skipped because of unrelated
    discussions.
3.  AI-generated follow-ups must have strict limits.
4.  Resume-based questions must examine actual candidate contributions.
5.  Core-concept evaluation must test understanding and application.
6.  Coding correctness must be based on actual execution results.
7.  Technical readiness contributes 98% to the overall score.
8.  Communication contributes 2% to the overall score.
9.  Behavioural evaluation must use an explicit scoring rubric.
10. Scores must have supporting evidence.
11. Student credits must be managed through an auditable transaction
    ledger.
12. Trainer-assigned interviews are institution-funded.
13. Self-service interviews consume student credits.
14. Trainers can work across multiple institutions.
15. A student can belong to only one institution at a time.
16. Institution transfers require Super Admin approval and supporting
    evidence.
17. Students are associated through institution membership and session
    enrolment, not permanent trainer ownership.
18. Multiple trainers can conduct different classes simultaneously
    within one institution.
19. Trainers cannot access institution-wide reports or management.
20. Institution-wide reports and management are Super Admin-only.
21. Initial proctoring must not use webcam or screen recording.
22. System-design canvas belongs to Phase 2.
23. Historical reports must preserve the configuration and rubric used
    during the original interview.

------------------------------------------------------------------------

# 24. Acceptance criteria

The initial release will be considered functionally complete when:

-   Super Admin can manage trainers and institutions.
-   Trainers can operate across multiple institutions.
-   Multiple trainers can manage authorised sessions within one
    institution.
-   Multiple classes can run concurrently without state interference.
-   Trainers can access only their authorised sessions, groups and
    students.
-   Institution-wide reports and management are available only to Super
    Admin.
-   Trainers can create named groups within authorised sessions.
-   Every group has a required name that appears consistently in the UI
    and reports.
-   A temporary key is associated with exactly the intended group and
    supports first-time registration and existing-student group joining.
-   First-time registration with a valid key automatically creates the
    account and adds the student to the associated group.
-   An existing student can redeem a valid key to join the associated
    group without creating a duplicate account.
-   Temporary group-key validity is configurable and independent of
    group/student access periods.
-   Key expiry or revocation does not remove existing memberships or
    shorten access periods.
-   Each group has its own configurable access period.
-   Authorised Admin/Trainer users and Super Admin can extend or reduce
    group/student access periods within their scope, with audit history.
-   A student cannot have more than three concurrent group memberships.
-   The three-group limit and duplicate-membership checks are enforced
    server-side and transactionally.
-   A student can belong to only one institution at a time; group keys
    cannot bypass institution-transfer approval.
-   A student can belong to only one institution at a time.
-   Institution changes require Super Admin approval and supporting
    documents.
-   Students receive five initial self-service interview credits.
-   Credits are deducted only after the first question is successfully
    delivered.
-   Trainer-assigned interviews are institution-funded and do not
    consume student credits.
-   Additional credit requests and approvals work.
-   Students can independently create interviews using available
    credits.
-   Trainers can create and assign individual and group interviews.
-   Interview duration is configurable with a 30-minute default.
-   Resume and job-role onboarding works.
-   Core technical concepts are evaluated.
-   Project and internship discussions support limited AI follow-ups.
-   Mandatory question coverage is maintained.
-   AI cannot derail the assigned role or interview plan.
-   Multi-turn memory supports relevant follow-ups.
-   Job descriptions inform role calibration.
-   Coding questions and execution results are integrated from the
    external coding platform.
-   System-design questions are supported.
-   Technical and behavioural evaluations are generated.
-   Communication contributes only 2% to the overall score.
-   Evidence-backed reports are generated.
-   Speech feedback is available.
-   Lightweight proctoring events are captured.
-   No webcam or screen recording is performed in the initial release.
-   Students and trainers can access authorised reports.
-   Excel and PDF downloads work.
-   Trainer group analytics and Super Admin institution analytics work.

------------------------------------------------------------------------

# 25. Core product principle

The platform is not simply an AI mock interview application.

It is a structured placement-readiness assessment and improvement
system.

**The AI controls the conversation. The backend controls the interview.
The evidence controls the score.**

The platform must tell each student:

-   What they know.
-   What they do not understand.
-   Where their technical weaknesses exist.
-   How effectively they solve problems.
-   How well they communicate.
-   What they should learn next.
-   Whether they are improving over time.

The ultimate objective is to make placement readiness measurable,
explainable and improvable.
