# MCS Project Changelog

[Back to README](./README.md)

This file preserves the detailed V2–V12 notes supplied with the final project folder. Private student identifiers, school email domains, and credential examples have been replaced with synthetic values for the public repository.

This changelog keeps the old version history from README. The original record did not have a separate V10 section, so V10 is not added here.

## Recent V12 Maintenance

- Loaded `.env` automatically before `create_app()` reads configuration. The root `.env` is loaded first, then `project_v12/.env` overrides it.
- Moved import demo Excel files into `project_v12/import_files/` so the submitted project folder is self-contained.
- Updated README import paths from `../import_files/...` to `import_files/...`.
- Changed the test command to `python -m unittest discover -s tests`.
- Moved the old stage 3 sanity check into `tests/test_stage3_sanity.py` and made it discoverable by unittest.
- Fixed mentor student detail view so a new mentor can see a student's previous interview records, while edit/delete access is still limited to the current mentor's own records.
- Added regression coverage for the previous-records access rule.
- Added short module comments to Python files and clearer responsibility comments for workflow control, mappers, and entity models.
- Added README explanation for MVC and three-tier structure:
  - Boundary objects: `app/templates`
  - Control objects: `app/controller`
  - Entity objects: `app/models`
  - Mappers: `app/models/mappers`
  - Persistence: SQLAlchemy ORM
- Removed normal `.git*` files for a cleaner submission package.

## V12

- Allowed one faculty to have more than one active Faculty Consultant. Adding a new FC no longer deactivates other active FCs in the same faculty.
- Reduced student log noise. Homepage, dashboard, and normal navigation clicks are no longer logged as main checklist actions.
- Changed the FC log page to search first, then view. It no longer loads all faculty logs by default.
- Added student reference lists to FC and Supporting Staff log pages to reduce manual Student ID typing.
- Added an Academic Year selector on Student Detail. Users can view one year or all historical group, mentor, and interview records.
- Added strict same-major checks for Change Mentor. Only active mentors from the same major and without an active MCP group are shown as candidates.
- Improved Add Student to Group with reassignment notice, current group information, and better form layout.
- Improved Appendix B import errors. The system now distinguishes faculty-major mismatch, group-major conflict, student-major conflict, and permission-scope errors.
- Required students to receive an appointment invitation before booking a slot.
- Kept appointment invitations visible in Student Inbox with a `Make Appointment` action.
- Hid `appointment_notice` messages from normal Inbox and Outbox while keeping them as system notification data.
- Unified the appointment flow for Mentor, FC, and Coordinator hosts: invitation, slot, request, venue, notification.
- Improved appointment notification email content. It now includes the full 30-minute slot and venue.
- Changed Time Slot form to `Date + Start Time`; the system calculates the 30-minute end time.
- Limited student-initiated messages to the current mentor only. The page shows the current mentor directly.
- Added scoped reference lists to Mentor, FC, and Coordinator search, communication, and invitation pages.
- Reworked Search Mentor Info into a separate results page and group members page. Returning from student detail goes back to the correct group members result.
- Improved Special Case pages with student references and mentor, department, and coordinator context.
- Allowed Mentor export to accept multiple `student_ids` separated by commas or new lines.
- Changed Word export into a table-based format.
- Rebuilt bootstrap seed as "base database + import entry data".
- Seed keeps the basic demo accounts: `admin`, `support1`, `consultant1`, `mentor1`, `mentor5`, and `fm_free1` to `fm_free4`.
- Seed keeps five basic students. `9000000098` is an ungrouped student, and `9000000092` is kept for the Appendix B import scenario.
- Seed includes one outside-faculty student for warning tests.
- Seed includes logs and one interview record for `9000000091`.
- Seed sets `mentor1 -> 2025-2026-Y1 -> 9000000091`.
- Seed keeps `mentor5` as an available mentor without an active group for checklist testing.
- Student email generation and import now support institutional school-format email under `student.example.edu`.
- `9000000091` uses `9000000091@student.example.edu` for real notification demo.
- Appendix B demo file includes `9000000091 -> mentor1 -> 2025-2026-Y1` so import data matches seed data.
- Split README and changelog. README now focuses on startup, seed, import files, and checklist test flow.
- Improved FC Coordinator Excel Import back navigation. Import, preview, and result pages can return to Coordinator Setup.
- Changed FC Export Records into a preview and confirm flow.
- Improved export UI alignment and mobile layout.
- Added demo data paths needed for checklist export verification.
- Updated FC Word export to be closer to Appendix D. Major export content uses an outer rectangle, and each record uses an inner box from `Problem statements` to `Follow-up actions`.
- Fixed demo accounts `mentor1` and `coord1`. Removed the email conflict from `9000000073`, added `coord1 / pwd`, and fixed reseed cleanup related to `majors.department_id`.
- Aligned Special Case page with Long Description. Mentor side no longer shows an extra Action column; Coordinator side keeps forward action.
- Allowed students to reply to legal messages from FC and Coordinator, matching the requirement that each user can read and respond to messages.
- Added `Back to Communication` navigation to mentor appointment-related subpages.
- Improved appointment navigation. After mentor sends an invitation, the page goes to Set Available Time Slots. Student Inbox action is `Make Appointment`, then the student selects an available slot from `/student/appointments`.

## V11

- Continued fixing login boundary cases to avoid mixed states between account, active role, and session.
- Improved mentor and coordinator import consistency for email, login account, and import-result warnings.
- Unified Back and Previous navigation text, such as Back to Search Results, Back to Student Detail, and Back to Import Page.
- Updated project label to `MCS Project V11`.
- Changed message notification into automatic SMTP outbound email notice.
- Only receivers under `@student.example.edu` are sent real email. Normal statuses are `sent` and `not_configured`; SMTP errors show `failed`.
- Changed demo student `9000000091` to `9000000091@student.example.edu`.
- Added a real school-email test scenario for `9000000073`.
- Explained that SMTP authorization code does not need to be generated every run. It only needs renewal if revoked, expired, or leaked.
- Student homepage now directly shows student information and does not show interview records.
- Student homepage keeps `Check Mentor Info` and `Communication`. `View Available Time Slots` and `Make Appointment` were moved under Student Communication.
- Inbox, Outbox, Reply pages, and SMTP email body now display message sent time in Beijing time.

## V9

- Updated project label to `MCS Project V9`.
- Removed `app/services/`. Former service logic was moved into controller and mapper related folders.
- Added or reused controller modules for Excel import, notification, Word export, and workflow operations.
- Added `app/models/mappers/` for query mapping, serialization, import validation, and helper logic.
- Kept strict full Student ID search on the Mentor search page.
- Added `View all group members` for mentors to view active students in their active groups.
- Changed Supporting Staff View Log Information to search by Student ID. It no longer shows all student logs by default.
- Added Student ID search to FC View Log Information. Searching a student outside the faculty now shows a warning.
- Simplified the Administrator faculty table to avoid repeated faculty names.
- When MCP Coordinator receives a mentor-forwarded special case, the Student column shows the student name and links to readonly records.
- Excel imports and Word exports are no longer stored long-term in `instance/uploads` or `instance/exports`.
- Exported files are generated and downloaded immediately. The system only keeps lightweight metadata and scope records.
- Normal import demo files are now stored in `import_files/`.

## V8

- Updated project label to `MCS Project V8`.
- Removed old tutorial demo code, including `Book`, legacy `Teacher/Human`, and old `book/teacher/student/user` controllers.
- Removed autocomplete and `/lookup/*` routes. Forms now use normal inputs.
- Changed search rules to strict matching. Student search uses full Student ID. Mentor search uses exact mentor name, email, group code, or numeric group ID.
- Removed message unread/read status and red-dot reminders. Message reply/respond and email notification status were kept.
- Removed the cancelled state and `cancel()` method from `TimeSlot`. Available slot deletion now deletes the record directly.
- Kept JSON API return, `Message.attachment`, `Appointment.cancel()`, `Appointment.complete()`, and multi-role `/roles` entry.
- FC export records now supports exact filtering by department, major, mentor, and student name or ID.

## V7

- Updated README to Chinese and project label to `MCS Project V7`.
- Expanded demo seed data for multiple mentors, groups, departments, and faculties.
- Added `mentor2`, `mentor3`, and `mentor4` to cover same department, same faculty different department, and outside faculty cases.
- Added students `9000000093` to `9000000097` to cover no record, multiple records, other mentor, other department, and other faculty cases.
- Kept `9000000092` as a student who will be assigned after Appendix B import.
- Added `9000000098` as a stable ungrouped student.
- Made seed rerunnable. Existing demo data is refreshed to the expected state.
- Changed search and management forms to clearer field inputs, reducing ambiguity from large candidate lists.
- Added deactivate support for FC coordinator assignment and excluded Faculty Consultants when assigning a coordinator.
- Allowed update for available time slots with no appointment. Cancel now deletes the slot directly.
- Moved appointment functions from homepage into the communication entry.
- Changed mentor record list to vertical cards. Modify and Add use dialogs to avoid accidental save by pressing Enter.
- Search Student now first opens Student Information Page. Mentor can enter Edit Records; FC and Coordinator enter View Records.
- Added My Group Members for mentors to view active group students and enter record pages.

## V6

- Required Student ID to contain digits only.
- Added configurable Student ID length check through `MCS_STUDENT_ID_LENGTH`.
- Setting `MCS_STUDENT_ID_LENGTH=0` disables length checking but keeps the digits-only rule.
- Added stricter positive digit-only validation for Mentor ID and other numeric record IDs.
- Updated demo student accounts to the current 10-digit real demo ID format.
- Added `MCS_STUDENT_EMAIL_DOMAIN` support for generating student email under different domains.

## V5

- Added student personal information page in both JSON and HTML.
- Expanded message sending scope:
  - Mentor can send to own-group students.
  - FC can send to faculty students or same-faculty MCP Coordinators.
  - MCP Coordinator can send to department students, connected mentors, or same-faculty FCs.
- Added notification logic to store email notification status for in-system messages.
- Invalid or broken `.xlsx` files now return readable import errors.
- Added length limits for organization and account input.
- Faculty code is normalized to uppercase.
- Duplicate checks are now case-insensitive.
- Prevented deactivating active parent data in ways that would leave child data orphaned or misleading.

## V4

- Cleared old session data after failed login to avoid old role permissions staying in Notice or Home entry.
- Mentor search result now shows Group ID, Academic Year, and View Members.
- Added group member pages and readonly interview-record pages for FC and MCP Coordinator.
- Improved FC student search by mentor name.
- Message pages now show readable user name, account, and role instead of internal User ID.
- Inbox supports reply.
- Mentor appointment page keeps confirmed appointments visible.
- Student pages now consistently check whether the student has an assigned MCP group.
- Prevented student or faculty-member accounts from being converted into Supporting Staff.
- Manual MCP Coordinator assignment now deactivates the old active coordinator in the same department.

## V3

- Split Administrator setup into Faculty Consultants, Faculties/Departments/Majors, and Supporting Staff pages.
- Added search inputs for large data objects, including students, faculty members, mentors, and MCP groups.
- Kept dropdown or Quick Reference for small stable data.
- Improved department and major labels by showing parent context.
- Simplified homepage text and removed the global top Back button.
- Improved message entry and inbox/outbox pages.
- Added more search-input support.

## V2

- Replaced SQLAlchemy stack traces from duplicate faculty, department, major, and user data with readable warnings.
- Replaced common `get_or_404` and direct `int(...)` conversions with form validation helpers.
- Reduced confusing errors caused by invalid internal IDs.
- Replaced several hidden ID inputs with dropdowns.
- Added visible current data and assignment relationships on pages.
- Added Administrator management for organization, Faculty Consultant, and Supporting Staff.
- Improved UI style with cards, spacing, status pills, responsive tables, and mobile display.
