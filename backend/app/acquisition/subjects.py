"""Seed subject taxonomy for autonomous discovery.

Arabic keywords are *search phrases* (typical chapter wording), not claims about
any ruling. ``category_ids`` are Shamela category ids (from the live MCP tool
schema): 1 العقيدة, 4 علوم القرآن, 10 علوم الحديث, 11 أصول الفقه,
12 القواعد الفقهية, 16 الفقه الشافعي, 21 الفرائض والوصايا, 23 الرقائق والآداب.
``None`` means "use ACQUISITION_FIQH_CATEGORY_IDS" (fiqh subjects, Shafi'i first).
"""

from dataclasses import dataclass

from app.acquisition.connectors.base import SubjectQuery

# Shamela category id -> madhhab tag. Only the four explicit madhhab categories map;
# everything else stays NULL ("general") unless the source says otherwise.
SHAMELA_MADHHAB_CATEGORIES: dict[int, str] = {14: "hanafi", 15: "maliki", 16: "shafii", 17: "hanbali"}


@dataclass(frozen=True)
class SubjectSeed:
    key: str
    label_id: str
    label_ar: str
    keywords_ar: tuple[str, ...]
    keywords_id: tuple[str, ...] = ()
    category_ids: tuple[int, ...] | None = None
    risk_level: str = "normal"
    priority: int = 100

    def to_query(self, fiqh_category_ids: list[int]) -> SubjectQuery:
        cats = self.category_ids if self.category_ids is not None else tuple(fiqh_category_ids)
        return SubjectQuery(
            key=self.key,
            label_id=self.label_id,
            keywords_ar=self.keywords_ar,
            keywords_id=self.keywords_id,
            category_hints=tuple(str(c) for c in cats),
        )


SUBJECT_SEEDS: tuple[SubjectSeed, ...] = (
    SubjectSeed("thaharah", "Thaharah (bersuci)", "الطهارة", ("كتاب الطهارة", "أقسام المياه"), ("thaharah", "bersuci"), priority=10),
    SubjectSeed("wudhu", "Wudhu", "الوضوء", ("فروض الوضوء", "سنن الوضوء", "نواقض الوضوء"), ("wudhu",), priority=10),
    SubjectSeed("tayammum", "Tayammum", "التيمم", ("باب التيمم", "شروط التيمم"), ("tayammum",), priority=20),
    SubjectSeed("ghusl", "Mandi wajib (ghusl)", "الغسل", ("موجبات الغسل", "فروض الغسل"), ("mandi wajib", "mandi junub"), priority=15),
    SubjectSeed("najis", "Najis dan cara menyucikannya", "النجاسة", ("إزالة النجاسة", "باب النجاسة"), ("najis",), priority=20),
    SubjectSeed("haid", "Haid, nifas, istihadhah", "الحيض", ("باب الحيض", "أقل الحيض وأكثره", "الاستحاضة"), ("haid", "nifas"), priority=20),
    SubjectSeed("shalat", "Shalat", "الصلاة", ("أركان الصلاة", "شروط الصلاة", "مبطلات الصلاة"), ("shalat", "sholat"), priority=10),
    SubjectSeed("shalat_jamaah", "Shalat berjamaah", "صلاة الجماعة", ("صلاة الجماعة", "شروط الاقتداء"), ("shalat jamaah",), priority=30),
    SubjectSeed("jumat", "Shalat Jumat", "الجمعة", ("صلاة الجمعة", "شروط الجمعة", "خطبة الجمعة"), ("jumat",), priority=30),
    SubjectSeed("jenazah", "Jenazah", "الجنائز", ("كتاب الجنائز", "غسل الميت", "الصلاة على الميت"), ("jenazah",), priority=30),
    SubjectSeed("puasa", "Puasa", "الصيام", ("كتاب الصيام", "مفطرات الصائم", "شروط الصوم"), ("puasa", "shaum"), priority=15),
    SubjectSeed("zakat", "Zakat", "الزكاة", ("كتاب الزكاة", "زكاة الفطر", "نصاب الزكاة"), ("zakat",), priority=20),
    SubjectSeed("haji_umrah", "Haji dan umrah", "الحج والعمرة", ("أركان الحج", "واجبات الحج", "العمرة"), ("haji", "umrah"), priority=30),
    SubjectSeed("qurban_aqiqah", "Qurban dan aqiqah", "الأضحية والعقيقة", ("باب الأضحية", "العقيقة"), ("qurban", "aqiqah"), priority=30),
    SubjectSeed("muamalah", "Muamalah / jual beli", "البيع", ("كتاب البيع", "شروط البيع", "خيار المجلس"), ("jual beli", "muamalah"), priority=40),
    SubjectSeed("riba", "Riba", "الربا", ("باب الربا", "ربا الفضل"), ("riba",), priority=40),
    SubjectSeed("nikah", "Nikah", "النكاح", ("كتاب النكاح", "أركان النكاح", "الولي في النكاح"), ("nikah", "pernikahan"), priority=40),
    SubjectSeed("talak", "Talak (perceraian)", "الطلاق", ("كتاب الطلاق", "صريح الطلاق وكنايته"), ("talak", "cerai"), risk_level="high", priority=50),
    SubjectSeed("waris", "Waris / faraid", "الفرائض", ("كتاب الفرائض", "أصحاب الفروض"), ("waris", "faraid"), risk_level="high", priority=50),
    SubjectSeed("makanan", "Makanan halal dan haram", "الأطعمة", ("كتاب الأطعمة", "ما يحل أكله وما يحرم"), ("makanan halal",), priority=40),
    SubjectSeed("aqidah", "Aqidah", "العقيدة", ("صفات الله تعالى", "الإيمان بالقدر"), ("aqidah", "tauhid"), category_ids=(1,), priority=40),
    SubjectSeed("akhlak", "Akhlak dan tasawuf", "الآداب والرقائق", ("آداب طالب العلم", "التوبة"), ("akhlak", "tasawuf"), category_ids=(23,), priority=50),
    SubjectSeed("usul_fiqh", "Ushul fiqh", "أصول الفقه", ("تعريف أصول الفقه", "الأمر يقتضي الوجوب"), ("ushul fiqh",), category_ids=(11,), priority=60),
    SubjectSeed("qawaid_fiqhiyyah", "Qawaid fiqhiyyah", "القواعد الفقهية", ("اليقين لا يزول بالشك", "المشقة تجلب التيسير"), ("kaidah fikih",), category_ids=(12,), priority=60),
    SubjectSeed("ulumul_quran", "Ulumul Quran", "علوم القرآن", ("أسباب النزول", "الناسخ والمنسوخ"), ("ulumul quran",), category_ids=(4,), priority=60),
    SubjectSeed("ulumul_hadits", "Ulumul hadits", "علوم الحديث", ("الحديث الصحيح", "الحديث الحسن"), ("mustalah hadits",), category_ids=(10,), priority=60),
    SubjectSeed("istilah", "Istilah fiqh dan ushul", "المصطلحات", ("تعريف الفرض والواجب", "المطلق والمقيد"), ("istilah",), category_ids=(11, 12), priority=70),
)

SUBJECTS_BY_KEY: dict[str, SubjectSeed] = {s.key: s for s in SUBJECT_SEEDS}
