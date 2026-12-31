# Changelog

## Not released yet

### Fixed

- A link with a backslash in its host (`https://evil.test\.instapay.eg/`) was reported as InstaPay's own site. A browser opens `evil.test`, and now so does the report.
- A link followed directly by an emoji was cut wrong or lost (`https://evil.test👇`).
- Phone numbers, emails and other personal data inside links survived `redact()`, for example `t.me/+2010...` and `wa[.]me/2010...`.
- Common ways to write a mobile number were missed: `(010) 0000 0001`, `010 - 0000 0001`, `010/00000001`, two spaces, long dashes, or every digit apart.
- A date followed by a number (`01-10-2026 123`) was read as a phone number.
- "Don’t share your code", with the apostrophe phones type, was reported as a request for the code. So was "we will never ask you to send us your password".
- "لا تقلق ابعتلي الكود" (don't worry, send me the code) is now reported.
- Impossible IP addresses (`999.999.1.1`) are no longer links, and addresses written as one number are.
- A bracket that belongs to a link (`/a_(b)`) stays in it.
- Long texts took minutes, because the time grew with the square of their length. 250,000 characters now take about a second.
- The command line explains a missing file or a wrong encoding instead of printing a traceback, and reads the UTF-16 files PowerShell writes.

### Added

- New types `iban`, `card` and `national_id`. `redact()` hides them by default.
- New host attributes `ip_address` and `backslash_in_url`.
- Words dressed up with strike-through marks or Cyrillic capitals (`СІВ`) are matched.
- Egyptian landlines written with `+20`.

## 0.1.0

First version.
