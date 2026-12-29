# Skill finder

Skills are written instructions that make an agent better at one job. They can also hide harmful instructions, so nothing is used until it is checked and you accept it.

1. **Find:** ask Kit in Nod, or run `python3 ge.py skills find "instagram captions"` (needs Node.js 22.20 or newer).
2. **Check:** `python3 ge.py skills check owner/repo` scans every skill in that repo with NVIDIA's SkillSpector and adds it to the **skills** table. Without a name, it checks the two starter repos (marketing and UI/UX) and everything Kit suggested.
3. **Decide:** read the risk and the skill itself in Baserow. Set Status to **accepted** or **rejected**.
4. **Install:** `python3 ge.py skills install` copies the accepted ones to `approved-skills/`, at exactly the version that was checked.
5. **Use:** in Nod, open Settings > Skills > Import and paste the `SKILL.md`. The files also work in Claude Code.

A low risk score is not a promise. Read a skill before you accept it.

When we checked the UI/UX repo `nextlevelbuilder/ui-ux-pro-max-skill` on 29 December 2026, `banner-design` and `slides` were rated safe, but `brand`, `design`, `design-system` and the main `ui-ux-pro-max` were rated "do not install". The checker can be wrong, so read its notes before you decide. The main skill is very large, and its check takes about six minutes.
