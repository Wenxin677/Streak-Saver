# Fixed header

The top bar (logo, tabs, profile, theme, Log out) now stays at the top of the screen while the page scrolls.

- `templates/base.html`: the header's wrapper gets the `bar-wrap` class.
- `assets/css/app.css`: `.bar-wrap` is `position: sticky; top: 0` above the page content (z-index 50, below the toasts).

Not checked in a browser here; check on the live site.
