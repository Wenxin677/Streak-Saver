# Settings shows one section again

The Settings page showed every section at once instead of the one picked on the left.

- Cause: the helper update notice (#54) gave the hidden `#autoread` element in `templates/base.html` a `data-settings` attribute. It comes before the Settings page in the document, so `assets/js/settings.js` marked that element with the picked section and the panels never hid.
- Fix: `assets/js/settings.js` looks for `.set[data-settings]`, the Settings page wrapper only.

Checked in a local browser (Playwright): opening Settings from the top bar and directly shows only Start here; each link on the left shows only its own section.
