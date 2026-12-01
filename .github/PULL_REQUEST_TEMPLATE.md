## What changed

<!-- One paragraph. Which behaviour, document, or number moved? -->

## Why

<!-- Link the issue or describe the failure mode. -->

## Verification

- [ ] `python scripts/check_doc_links.py`
- [ ] `python scripts/check_docs_i18n.py`
- [ ] `python scripts/check_release_hygiene.py`
- [ ] `python -m pytest -q`
- [ ] numbers reproduced with `python scripts/reproduce_key_numbers.py` (if the PR touches published numbers)

## Notes for reviewers

<!-- Trade-offs, follow-ups, things deliberately not done. -->
