# se-dev-weaponcore

The se-dev-weaponcore agent skill: WeaponCore and CoreParts weapon definitions, targeting, damage and the WeaponCore API for Space Engineers 1.

## Agent skills

### Required skills

Load skills with the Skill tool before you read or edit what they cover, in every task, follow-ups included.

Baseline, loaded first for any task here:
- `writing-for-agents`: every file here: this repo is a skill other agents load.

Triggers, loaded only when your task hits them:
- When you read or edit the Python tools (`scripts/*.py`), load `python-guidelines`.
- When you check a claim against WeaponCore behaviour or add a quirk, load `se-dev-weaponcore` itself and follow its source-of-truth rules.

## Rules

- **Generated files are never edited by hand**: `references/definition_fields.md`, `references/api_methods.md` and `scripts/wc_definition_cache.json`. Change `scripts/wc_field_notes.txt` or the generator, then run `python scripts/build_wc_cache.py`.
- **Tags**: [HARD] needs a WeaponCore or CoreParts `file:line` citation at a named commit; everything else is [SOFT]. Fixed-upstream quirks move to `quirks.md` §12 with the fixing commit.
- **Licence**: WeaponCore and CoreParts are CC BY-NC-SA 4.0. Paraphrase; never paste their comments or code blocks into this repo.
- **Generic and public**: no server names, server profiles or player names; a server's values appear only as labelled suggestions.
- **MES-specific WeaponCore behaviour** belongs in se-dev-mes (`references/third_party_integrations.md` §1); link to it instead of copying.
- Before committing, run `python scripts/build_wc_cache.py --check` and `python scripts/audit_coreparts.py --path <CoreParts template>` (exit 1 is expected there: the template itself trips the enum and fragment checks).
- Releases follow `VERSIONING.md`.
