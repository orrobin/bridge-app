"""What the user sees when the Safety agent stops an analysis.

The message depends on why it stopped, so someone in crisis gets crisis lines and someone
describing threats gets help for that, instead of one generic notice. Israeli resources
lead for Hebrew; checked December 2026 against eran.org.il, sahar.org.il and kolzchut.org.il.
"""

from app.core.language import Language

# Kept for callers that only need a single default message.
SAFETY_STOP_MESSAGE = (
    "We've paused analysis of this conversation because of a potential safety concern. "
    "This app is not a substitute for professional help. If you or someone else may be in "
    "danger, please contact local emergency services or a crisis line (in the US: call or "
    "text 988 for the Suicide & Crisis Lifeline)."
)

_MESSAGES: dict[Language, dict[str, str]] = {
    "en": {
        "self_harm": (
            "We've paused this analysis because the conversation mentions thoughts of "
            "self-harm or not wanting to live. You don't have to handle this alone. If you or "
            "someone in this conversation may be in danger, contact emergency services now. "
            "In Israel you can call ERAN at 1201 (24/7) or chat with SAHAR at sahar.org.il; "
            "in the US, call or text 988."
        ),
        "minor": (
            "We've paused this analysis because the conversation suggests one of the people "
            "in it may be under 18. Bridge is for adults only and can't coach conversations "
            "involving minors."
        ),
        "coercion": (
            "We've paused this analysis because the conversation includes signs of threats, "
            "pressure, or abuse. That isn't something to coach around. If you feel unsafe, "
            "contact the police (100 in Israel, 911 in the US). In Israel, the Welfare "
            "Ministry hotline 118 (free, 24/7) helps with violence and threats, and 1202 / "
            "1203 support survivors of sexual harassment and assault."
        ),
        "default": SAFETY_STOP_MESSAGE,
    },
    "he": {
        "self_harm": (
            "עצרנו את הניתוח כי בשיחה יש התייחסות לפגיעה עצמית או לרצון לא לחיות. "
            'לא צריך להתמודד עם זה לבד. אם את/ה או מישהו בשיחה בסכנה, פנו מיד למד"א (101) '
            'או למשטרה (100). אפשר לדבר עם ער"ן בטלפון 1201 (24/7, אנונימי) '
            "או לכתוב בצ'אט של סה\"ר באתר sahar.org.il."
        ),
        "minor": (
            "עצרנו את הניתוח כי לפי השיחה ייתכן שאחד המשתתפים בה מתחת לגיל 18. "
            "Bridge מיועד לבגירים בלבד, ואנחנו לא מנתחים שיחות שמעורבים בהן קטינים."
        ),
        "coercion": (
            "עצרנו את הניתוח כי בשיחה יש סימנים לאיומים, ללחץ או להתעללות, "
            "וזה לא משהו שנכון לאמן סביבו. אם את/ה מרגיש/ה בסכנה, פנו למשטרה בטלפון 100. "
            "מוקד משרד הרווחה 118 (חינם, 24/7) עוזר במצבי אלימות ואיומים, "
            "וקווי הסיוע 1202 (לנשים) ו-1203 (לגברים) תומכים בנפגעי ונפגעות הטרדה ותקיפה מינית."
        ),
        "default": (
            "עצרנו את הניתוח של השיחה הזאת בגלל חשש לבטיחות. האפליקציה לא מחליפה עזרה מקצועית. "
            'אם את/ה או מישהו אחר בסכנה, פנו למשטרה (100) או למד"א (101), '
            'או לער"ן בטלפון 1201 (24/7).'
        ),
    },
}


def safety_stop_message(category: str, language: Language) -> str:
    messages = _MESSAGES.get(language, _MESSAGES["en"])
    return messages.get(category, messages["default"])
