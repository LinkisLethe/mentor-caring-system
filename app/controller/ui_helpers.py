"""Small response helpers shared by HTML and JSON controller actions."""

from flask import flash, jsonify, redirect, render_template, request, url_for


def wants_json_response():
    if request.is_json:
        return True
    best = request.accept_mimetypes.best_match(["text/html", "application/json"])
    return best == "application/json" and (
        request.accept_mimetypes["application/json"]
        >= request.accept_mimetypes["text/html"]
    )


def html_or_json(payload, template_name, **context):
    if wants_json_response():
        return jsonify(payload)
    return render_template(template_name, **context)


def created_html_or_json(payload, redirect_endpoint=None, success_message="Saved successfully.", **redirect_values):
    if wants_json_response():
        return jsonify(payload), 201
    flash(success_message, "success")
    if redirect_endpoint:
        return redirect(url_for(redirect_endpoint, **redirect_values))
    return render_template("success.html", title="Saved", message=success_message)


def updated_html_or_json(payload, redirect_endpoint=None, success_message="Saved successfully.", **redirect_values):
    if wants_json_response():
        return jsonify(payload)
    flash(success_message, "success")
    if redirect_endpoint:
        return redirect(url_for(redirect_endpoint, **redirect_values))
    return render_template("success.html", title="Saved", message=success_message)
