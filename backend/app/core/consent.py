# Bumping this invalidates prior consent records, forcing re-consent on the current
# other-party-non-consent notice text (SAD Phase 5.1 / 1.6).
CURRENT_NOTICE_VERSION = "2026-07-01-v1"

OTHER_PARTY_NOTICE_TEXT = (
    "We'll redact names and other identifying details before analysis. The other "
    "person in this conversation did not consent to being analyzed by this app, so "
    "we minimize what we keep about them and never build a long-term profile of them."
)

# Same notice, same version, in Hebrew: a translation doesn't change what was agreed to.
OTHER_PARTY_NOTICE_TEXT_HE = (
    "לפני הניתוח אנחנו מסירים שמות ופרטים מזהים אחרים. האדם השני בשיחה לא הסכים "
    "שהאפליקציה תנתח אותו, ולכן אנחנו שומרים עליו כמה שפחות מידע ולעולם לא בונים עליו "
    "פרופיל לטווח ארוך. השיחה שהעלית נמחקת אוטומטית אחרי 30 יום."
)

NOTICE_TEXTS = {"en": OTHER_PARTY_NOTICE_TEXT, "he": OTHER_PARTY_NOTICE_TEXT_HE}
