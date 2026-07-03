# Application note — drafts

Replace `[...]` placeholders before sending. Attach the one-pager PDF; put the two
links (repo + live dashboard) both in the email body and on the one-pager.

---

## English (main draft)

**Subject:** Application, WM Data Analyst Intern — with a working prototype

Dear [Ms/Mr Last Name],

I am applying for the WM Data Analyst Internship in Zurich (start October 2026).
Rather than describing my skills, I built a small version of the job itself.

The problem I set: turn messy core-banking extracts into management information a
WM COO could act on. The result is a reproducible pipeline — Python and DuckDB SQL,
star schema, documented data-quality remediation — feeding an interactive dashboard
and a Power BI implementation kit (DAX measure library, build guide):

- Live dashboard: [GitHub Pages link]
- Code and documentation: [GitHub repo link]

One insight it surfaces: YTD asset growth of +4.9% decomposes into just 0.5pt net
new money and 4.4pt market effect — growth quality, not just growth.

I am completing my Master of Data Science alongside buy-side investment analysis
work, and I would bring the same approach to your reporting and dashboard agenda.
The one-page summary is attached; I would be glad to walk through the model or the
DAX in person.

Kind regards,
[Name] · [Phone] · [LinkedIn]

---

## Deutsch (Kurzvariante)

**Betreff:** Bewerbung WM Data Analyst Intern — mit funktionierendem Prototyp

Sehr geehrte/r [Frau/Herr Nachname],

für die ausgeschriebene Internship-Stelle in Zürich habe ich statt einer reinen
Bewerbung einen Arbeitsnachweis gebaut: eine reproduzierbare ETL-Pipeline (Python,
SQL) von Rohdaten bis zum Management-Dashboard, inklusive Datenqualitäts-Checks,
Sternschema, DAX-Measure-Bibliothek und Power-BI-Bauanleitung.

- Live-Dashboard: [Link] · Code: [Link]

Beispiel-Erkenntnis: +4.9% AUM-Wachstum YTD, davon nur 0.5pt Net New Money — der
Rest Markteffekt. Die einseitige Zusammenfassung liegt bei. Ich freue mich, das
Modell persönlich vorzustellen.

Freundliche Grüsse
[Name]

---

**Where the links go:** create a public GitHub repo, push this folder, then enable
*Settings → Pages → Deploy from branch → /docs*. The dashboard URL becomes
`https://[username].github.io/[repo]/`.
