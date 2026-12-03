"""Two tiny text helpers for the agent (plain word lists, no machine learning).

* guess_language: which language is the user writing in? Works on SHORT messages ("Zoek een stage in Antwerpen"),
  where statistical language detectors fail. Used to tell the model which language to answer in:
  a 7B model often answers in English even when asked in Dutch.
* looks_like_job_request: is this a question about vacancies / internships / student jobs? Used to make sure the
  model calls the search tool instead of answering from memory.
"""
from __future__ import annotations

import re

from app.geo import normalize

_WORDS = {
    "nl": {"zoek", "zoeken", "een", "ik", "naar", "voor", "het", "de", "van", "met", "wil", "kan", "mijn", "welke",
           "stage", "stages", "baan", "banen", "vacature", "vacatures", "studentenjob", "studentenjobs", "werk",
           "in", "bij", "graag", "jij", "u", "geef", "toon", "past", "beste", "wat", "hoe", "niet", "ook",
           "er", "is", "zijn", "geen", "op", "aan", "dat", "die", "dit", "maar", "wel", "nee", "ja", "hier", "uw", "je",
           "momenteel", "helaas", "kunt", "kan", "hebben", "heb", "als", "of", "om", "te"},
    "fr": {"chercher", "cherche", "cherchez", "un", "une", "je", "pour", "des", "les", "avec", "dans", "mon", "ma",
           "mes", "quel", "quelle", "quels", "emploi", "emplois", "stage", "stages", "offre", "offres", "boulot",
           "étudiant", "etudiant", "à", "a", "au", "du", "trouve", "trouver", "veux", "peux", "mieux", "quoi",
           "il", "pas", "ne", "est", "sont", "en", "que", "ce", "cela", "aucun", "aucune", "désolé", "non", "oui",
           "ni", "ailleurs", "existe", "n'y", "y", "qu'", "si", "ou", "plus", "sur", "par", "vos", "votre", "nos"},
    # German: mostly words that are NOT also Dutch or English ("in", "die", "was" are left out on purpose)
    "de": {"suche", "ich", "einen", "eine", "nach", "mit", "und", "der", "das", "dem", "gibt", "wie", "viele",
           "welche", "welcher", "passt", "mein", "meine", "meinem", "lebenslauf", "praktikum", "stelle", "stellen",
           "arbeit", "arbeiten", "darf", "kann", "bitte", "zeige", "zeig", "finde", "nicht", "auch", "ist", "sind",
           "derzeit", "gerade", "offen", "offene", "studentenjob", "ferienjob", "habe", "möchte", "brauche"},
    "en": {"find", "search", "the", "me", "for", "and", "with", "which", "what", "is", "are", "there", "any", "my",
           "a", "an", "to", "in", "of", "jobs", "job", "student", "write", "show", "tell", "best", "fits", "can",
           "i", "you", "about", "please", "how", "do", "does", "there", "no", "not", "this", "that", "here", "have",
           "has", "but", "sorry", "your", "at", "on", "it", "its", "if", "would", "like", "currently"},
}
_NAMES = {"nl": "Dutch", "fr": "French", "de": "German", "ru": "Russian", "en": "English"}

_JOB_WORDS = re.compile(
    r"\b(jobs?|vacanc\w*|vacatures?|stages?|stagiair\w*|stagiaire\w*|internships?|banen|baan|studentenjob\w*|"
    r"jobstudent\w*|emplois?|offres?|boulots?|jobistes?|hiring|opening|openings|career|carriere|carri\w+re|"
    r"postes?|recrut\w*|candidatures?|travail|werk|werken|functies?|solliciteer\w*|solliciteren|"
    r"stellen?|stellenangebot\w*|stellenanzeige\w*|praktik\w+|studentenjob\w*|ferienjob\w*|werkstudent\w*|"
    r"nebenjob\w*|minijob\w*|arbeitsstelle\w*|arbeitsplatz\w*|arbeitsplaetze|bewerb\w*|arbeit|arbeiten|"
    r"positions?|inter\w*ships?|interns?|apprentice\w*|traineeships?)\b"
    r"|работ\w*|ваканс\w*|стаж\w*|подработ\w*",
    re.IGNORECASE)


# Questions about the RULES of student work (not about one vacancy): answered from the knowledge files.
_KNOWLEDGE_WORDS = re.compile(
    r"\b(flexi\w*|studentencontract\w*|student contract|agreement|contract|contrat|overeenkomst|contrat (?:d')?[eé]tudiant|werkvergunning|work permit|"
    r"permis de travail|stageovereenkomst|internship agreement|convention de stage|sollicitatiegesprek|"
    r"job interview|interview tips|entretien d'embauche|motivation letter|motivatiebrief|"
    r"lettre de motivation|social security|sociale zekerheid|s[eé]curit[eé] sociale)\b"
    r"|\b(?:vorstellungsgespr\w+|bewerbungsschreiben|motivationsschreiben|arbeitserlaubnis|studentenvertrag|"
    r"praktikumsvertrag|sozialversicherung)\b"
    r"|\b(?:wie viele|wieviele|how many|hoeveel|combien)\b.{0,25}\b(?:stunden|hours|uren|heures)\b"
    r"|\b(?:mag|may|can|peux|puis|darf|kann)\b.{0,25}\b(?:werken|work|travailler|arbeiten)\b",
    re.IGNORECASE)


def guess_language(text: str) -> str | None:
    """'nl' | 'fr' | 'en' | 'ru' | None (unsure)."""
    if re.search(r"[Ѐ-ӿ]", text or ""):
        return "ru"
    words = re.findall(r"[\w']+", (text or "").lower())
    if not words:
        return None
    scores = {lang: sum(w in vocabulary for w in words) for lang, vocabulary in _WORDS.items()}
    # words shared by several languages ("a", "in", "stage") must not decide alone
    best = max(scores, key=lambda k: (scores[k], k == "en"))
    ranked = sorted(scores.values(), reverse=True)
    if ranked[0] < 2 or (len(ranked) > 1 and ranked[0] == ranked[1] and best != "en"):
        return None
    return best


def dominant_language(text: str) -> str | None:
    """The language a (longer) text is written in, or None when it is not clear. Stricter than guess_language:
    the winner must beat every other language, so a tie never counts as a match (used to score answers)."""
    cyrillic = len(re.findall(r"[\u0400-\u04FF]", text or ""))
    letters = len(re.findall(r"[^\W\d_]", text or ""))
    if letters and cyrillic / letters > 0.3:
        return "ru"
    words = re.findall(r"[\w']+", (text or "").lower())
    scores = {lang: sum(w in vocabulary for w in words) for lang, vocabulary in _WORDS.items()}
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    if not ranked or ranked[0][1] < 2 or ranked[0][1] == ranked[1][1]:
        return None
    return ranked[0][0]


def language_name(code: str | None) -> str | None:
    return _NAMES.get(code or "")


def reply_hint(user_text: str) -> str:
    """Text appended to the question the MODEL sees (not shown in the UI) when the user does not write English."""
    code = guess_language(user_text)
    if code in ("nl", "fr", "de", "ru"):
        return f"\n\n(Reply in {_NAMES[code]}.)"
    return ""


def looks_like_job_request(text: str) -> bool:
    return bool(_JOB_WORDS.search(normalize(text or "")) or _JOB_WORDS.search(text or ""))


# "which one fits my CV / is best for me" in the four languages: the user wants the vacancies compared with their CV
_COMPARE_WORDS = re.compile(
    r"\b(?:fits?|suits?|matches|match|best|better|compare|rank|which one|which job|which of|"
    r"past|passen|beste|vergelijk\w*|welke|"
    r"convient|conviennent|convenir|meilleur\w*|compar\w+|lequel|laquelle|lesquel\w*|"
    r"passt|passend\w*|vergleich\w*|welche\w*)\b", re.IGNORECASE)
_ABOUT_ME = re.compile(
    r"\b(?:my|me|cv|resume|profile|profiel|profil|mij|mijn|mon|ma|mes|moi|mich|mir|mein\w*|lebenslauf)\b", re.IGNORECASE)


def looks_like_compare_request(text: str) -> bool:
    """The question asks which vacancy fits the person (a compare word AND a word about the person)."""
    return bool(_COMPARE_WORDS.search(text or "") and _ABOUT_ME.search(text or ""))


def looks_like_knowledge_request(text: str) -> bool:
    """A question about the rules of student work (hours, contracts, flexi-jobs, permits, interviews ...)."""
    return bool(_KNOWLEDGE_WORDS.search(text or ""))
