# Fiqh & Madhhab Policy — Islamic AI

## 1. Supported Legal Schools (Madhhabs)

Islamic AI is architected to support the four recognized Sunni schools of jurisprudence:

- **Shafi'i** (**Default madhhab**)
- **Hanafi**
- **Maliki**
- **Hanbali**

This list and the Shafi'i default are enforced centrally in backend configuration (`app/core/config.py`) and mirrored in frontend configuration (`frontend/src/lib/config.ts`).

## 2. Core Fiqh Representation Rules (For Future Sprints)

1. **Explicit Madhhab Attribution:** Every fiqh ruling or explanation must explicitly state which madhhab it represents. Unattributed rulings are not permitted.
2. **Default Behavior (Shafi'i):** When a general-public user does not specify a madhhab, responses default to the **relied-upon (*mu'tamad*) position of the Shafi'i school**, clearly labeled as Shafi'i.
3. **No Silent Mixing (*Talfiq*):** The platform must never silently blend opinions from different schools into a single synthetic ruling. When multiple madhhabs are presented, each school's position must be clearly separated and cited.
4. **Respect for Valid Scholarly Disagreement (*Ikhtilaf*):** Differences among the four schools are presented neutrally, accurately, and respectfully without disparaging any recognized madhhab.
5. **No Independent *Ijtihad* or Personalized *Fatwa*:** The AI does not derive novel rulings directly from raw scriptural texts nor issue personalized fatwas for complex real-world cases.

## 3. Distinguishing Consensus, Majority, and School-Specific Positions

In future knowledge schemas and response templates, rulings will distinguish between:
- Established consensus (*ijma'*) where documented in verified sources
- The relied-upon (*mu'tamad*) position of the user's selected madhhab
- Notable differences across the other three schools when relevant and explicitly requested

## 4. Escalation to Qualified Scholars

For sensitive, context-dependent, or high-impact matters (e.g., divorce, inheritance division, financial contracts, medical-ethical dilemmas, or disputes), the platform must explicitly advise consulting a qualified scholar or local mufti.
