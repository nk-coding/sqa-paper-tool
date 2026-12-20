"""Validation groups for agents (ADR 2 §10, docs/develop/claim-verification.md#validation-groups):
list groups with their progress, create, rename, describe, reorder and delete them, assign claims, and
export the validation report. Agents organise; people verify and sign off: there is deliberately no
tool that signs a group off or revokes a sign-off (guard
``test_agents_can_group_claims_but_never_sign_off_a_group.py``)."""

from __future__ import annotations

import base64

from ...writing import groups, report_formats, validation_report
from ..common import AccessError, Viewer
from ..visibility import is_guest
from .common import Result, project, result, tool

ORGANISE = ("Groups are the units a person signs off (an RQ, the threats to validity, the numbers of the "
            "evaluation); only people sign off, once every claim of the group is verified.")


def _view(viewer: Viewer) -> dict:
    return {"external": viewer.external, "guest": is_guest(viewer)}


@tool("list_validation_groups", "projects:read",
      "The project's validation groups in order: name, description, progress (total, unverified, verified, "
      "rejected, changed; the checker's supports / partly / does_not_support / cannot_judge / pending; "
      "unsupported) and the people's sign-off (none | signed | changed = a member changed since), plus the "
      "counts of the ungrouped claims. Claims carry their `group_id` in list_claim_reviews. " + ORGANISE)
def list_validation_groups(conn, viewer: Viewer) -> Result:
    _row, who = project(conn, viewer, manuscript=False)
    return result(who, groups.list_groups(conn, who.project_id, **_view(viewer)))


@tool("create_validation_group", "projects:write",
      "Create a validation group named `group` (unique in the project, case-insensitive; optional "
      "`description`); it goes to the end of the order. " + ORGANISE)
def create_validation_group(conn, viewer: Viewer, group: str, description: str = "") -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    return result(who, {"group": groups.create(conn, who, group, description)})


@tool("update_validation_group", "projects:write",
      "Rename (`new_name`), describe (`description`) or move (`position`, 0-based place in the order) a "
      "validation group named by `group` (its id or current name).")
def update_validation_group(conn, viewer: Viewer, group: str, new_name: str | None = None,
                            description: str | None = None, position: int | None = None) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    out = groups.update(conn, who, group, name=new_name, description=description,
                        position=None if position is None else int(position))
    return result(who, {"group": out})


@tool("delete_validation_group", "projects:write",
      "Delete a validation group (id or name); its claims become ungrouped, the claims themselves stay.")
def delete_validation_group(conn, viewer: Viewer, group: str) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    return result(who, {"deleted": groups.delete(conn, who, group)})


@tool("assign_claims_to_group", "projects:write",
      "Put claims (ids from list_claim_reviews / list_project_claims, at most 500) into the validation group "
      "`group` (id or name); `group` null or '' ungroups them. A claim is in at most one group.")
def assign_claims_to_group(conn, viewer: Viewer, claims: list[str], group: str | None = None) -> Result:
    _row, who = project(conn, viewer, "editor", manuscript=False)
    if isinstance(claims, str):
        claims = [claims]
    return result(who, groups.assign(conn, who, list(claims or []), group or None))


@tool("export_validation_report", "projects:read",
      "The validation report of one group (`group`: id or name) or of all groups: per group the sign-off "
      "and counts, per claim the sentence, file:line, review (who, when, note), checker verdict and "
      "rationale, and every evidence item with address, version, title, BibTeX key and the cited excerpt. "
      "`format`: md | tex | html (text in `content`) or zip (base64 in `content_base64`, with evidence/). "
      "Confidential evidence is listed with address, title, key and locator; its excerpt is withheld.")
def export_validation_report(conn, viewer: Viewer, group: str | None = None, format: str = "md") -> Result:
    _row, who = project(conn, viewer, manuscript=False)
    if is_guest(viewer):
        raise AccessError("share-link guests cannot export the validation report", "forbidden", 403)
    if format not in report_formats.FORMATS:
        raise AccessError(f"format must be one of {', '.join(report_formats.FORMATS)}", "invalid", 422)
    report = validation_report.collect(conn, who.project_id, group or None)
    body = report_formats.render(report, format)
    out = {"format": format, "filename": report_formats.filename(report, format),
           "groups": [g["name"] for g in report["groups"]]}
    if format == "zip":
        return result(who, {**out, "content_base64": base64.b64encode(body).decode("ascii")})
    return result(who, {**out, "content": body.decode("utf-8")})
