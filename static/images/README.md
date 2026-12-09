# Static image assets

Place project-owned image assets used by the user interface in this directory.

Guidelines:
- Prefer optimized SVG or WebP assets where appropriate.
- Use descriptive, lowercase filenames with hyphens (for example, `library-logo.svg`).
- Provide meaningful alternative text when an image conveys information in a template.
- Avoid committing user-uploaded personal images, private documents, or oversized source files.
- Reference assets through Flask's `url_for('static', filename='images/<filename>')` helper in Jinja templates.
