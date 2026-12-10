"""SQLite ma'lumotlar bazasi sxemasi, boshlang'ich menyu va CRUD amallar."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import stat
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

BASE_DIR = Path(__file__).resolve().parent.parent


SEED_CATEGORIES = [
    ("Milliy taomlar", "milliy", 1),
    ("Kaboblar", "kabob", 2),
    ("Sho'rvalar", "shorva", 3),
    ("Salatlar", "salat", 4),
    ("Pishiriqlar", "pishiriq", 5),
    ("Ichimliklar", "ichimlik", 6),
    ("Shirinliklar", "shirinlik", 7),
]

# (category_slug, name, aliases, description, ingredients, allergens, price, prep_time_min, calories, is_spicy, is_vegetarian, is_available)
SEED_MENU_ITEMS = [
    (
        "milliy",
        "To'y oshi (Palov)",
        "osh, palov, plov, плов, той оши",
        "An'anaviy Toshkent to'y oshi: devzira guruch, yumshoq mol go'shti, sariq sabzi, no'xat va mayiz bilan.",
        "Devzira guruch, mol go'shti, sariq sabzi, piyoz, no'xat, mayiz, zira, o'simlik yog'i",
        "Yo'q",
        48000,
        15,
        680,
        False,
        False,
        True,
    ),
    (
        "milliy",
        "Qozon kabob",
        "qozon kabob, qozonkabob, казан кебаб, казан кабоб",
        "Qozonda qovurilgan sarxil qo'y qovurg'asi va oltinrang kartoshka, piyoz hamda ko'katlar bilan.",
        "Qo'y go'shti (qovurg'a), kartoshka, piyoz, zira, kashnich urug'i, ukrop",
        "Yo'q",
        65000,
        25,
        740,
        False,
        False,
        True,
    ),
    (
        "milliy",
        "Qo'l lag'mon",
        "lag'mon, lagman, лагман, qovurma lagmon",
        "Qo'lda cho'zilgan xamir, mayin mol go'shti, bulg'or qalampiri, selderey va maxsus qaylada.",
        "Bug'doy uni (xamir), mol go'shti, bulg'or qalampiri, pomidor, selderey, sarimsoq, soya sousi",
        "Gluten (bug'doy), Soya",
        44000,
        18,
        590,
        False,
        False,
        True,
    ),
    (
        "milliy",
        "Manti (5 dona)",
        "manti, manty, манты",
        "Yupqa xamirda bug'da pishirilgan, qo'lda to'g'ralgan mol go'shti va piyozli manti (smetana bilan).",
        "Bug'doy uni, mol go'shti, piyoz, qora murch, zira, smetana",
        "Gluten (bug'doy), Sut mahsuloti (smetana)",
        42000,
        20,
        540,
        False,
        False,
        True,
    ),
    (
        "milliy",
        "Norin",
        "norin, naryn, нарын",
        "Yupqa kesilgan xamir va mayin ot go'shti (yoki mol go'shti) zira hamda piyoz bilan tortiladi.",
        "Bug'doy uni, qaynatilgan go'sht, zira, piyoz, o'simlik yog'i",
        "Gluten (bug'doy)",
        45000,
        12,
        610,
        False,
        False,
        True,
    ),
    (
        "milliy",
        "Dimlama",
        "dimlama, дымляма",
        "O'z sharbatida dimlab pishirilgan qo'y go'shti, kartoshka, karam, sabzi va bulg'or qalampiri.",
        "Qo'y go'shti, kartoshka, karam, sabzi, bulg'or qalampiri, sarimsoq, ko'katlar",
        "Yo'q",
        46000,
        20,
        520,
        False,
        False,
        True,
    ),
    (
        "milliy",
        "Jiz-biz (Qo'y go'shti)",
        "jiz, jiz-biz, жиз, жизбиз",
        "Qizdirilgan tovada qovurilgan yumshoq qo'y go'shti bo'laklari, piyoz halqalari bilan.",
        "Qo'y go'shti, dumba yog'i, piyoz, zira, tuz",
        "Yo'q",
        68000,
        22,
        760,
        False,
        False,
        True,
    ),
    (
        "milliy",
        "Xonim (5 dona)",
        "xonim, xanum, ханум",
        "Bug'da pishirilgan yupqa xamir ruleti — mayda to'g'ralgan kartoshka va go'shtli, pomidor sousi bilan.",
        "Bug'doy uni, kartoshka, mol go'shti, piyoz, pomidor sousi",
        "Gluten (bug'doy)",
        36000,
        18,
        480,
        False,
        False,
        True,
    ),
    (
        "kabob",
        "Qiyma shashlik",
        "qiyma shashlik, lula kabob, шашлык, люля",
        "Ko'mirda pishirilgan sersuv mol va qo'y go'shtidan tayyorlangan an'anaviy qiyma shashlik.",
        "Mol go'shti, qo'y yog'i, piyoz, zira, kashnich, tuz",
        "Yo'q",
        24000,
        15,
        380,
        False,
        False,
        True,
    ),
    (
        "kabob",
        "Jaz shashlik (Mol go'shti)",
        "jaz shashlik, kuskovoy shashlik, shashlik, шашлык кусковой",
        "Maxsus marinadlangan sarxil mol go'shti bo'laklari ko'mirda pishirilgan.",
        "Mol lahm go'shti, piyoz, uzum sirkasi, ziravorlar",
        "Yo'q",
        32000,
        18,
        410,
        False,
        False,
        True,
    ),
    (
        "kabob",
        "Tovuq qanotcha shashlik",
        "tovuq shashlik, qanotcha, куриный шашлык, крылышки",
        "Qizartirib ko'mirda pishirilgan achchiq-shirin sousli tovuq qanotchalari.",
        "Tovuq qanotchalari, paprika, sarimsoq, asal, limon sharbati",
        "Asal",
        26000,
        16,
        360,
        True,
        False,
        True,
    ),
    (
        "kabob",
        "Qo'y qovurg'a shashlik",
        "qovurga shashlik, qoy shashlik, ребра шашлык",
        "Ko'mirda pishirilgan sersuv qo'y qovurg'asi shashligi.",
        "Qo'y qovurg'asi, piyoz, zira, kashnich, tuz",
        "Yo'q",
        38000,
        20,
        450,
        False,
        False,
        True,
    ),
    (
        "kabob",
        "Rulet shashlik (O'rama)",
        "rulet shashlik, orama shashlik, рулет шашлык",
        "Pishloq va dumba bilan o'ralgan lahm mol go'shti shashligi.",
        "Mol go'shti, pishloq, dumba yog'i, ziravorlar",
        "Sut mahsuloti (pishloq)",
        34000,
        18,
        430,
        False,
        False,
        True,
    ),
    (
        "kabob",
        "Jigar shashlik",
        "jigar shashlik, jigar, печень шашлык",
        "Dumba yog'i bilan ko'mirda pishirilgan yumshoq qo'y jigari shashligi.",
        "Qo'y jigari, dumba yog'i, zira, tuz",
        "Yo'q",
        22000,
        14,
        310,
        False,
        False,
        True,
    ),
    (
        "shorva",
        "Mastava",
        "mastava, мастава, shorva",
        "Guruchli, mayda to'g'ralgan mol go'shti va sabzavotli iliq milliy sho'rva, qatiq bilan tortiladi.",
        "Mol go'shti, guruch, kartoshka, sabzi, pomidor, qatiq, ko'katlar",
        "Sut mahsuloti (qatiq)",
        32000,
        10,
        340,
        False,
        False,
        True,
    ),
    (
        "shorva",
        "Chuchvara sho'rva",
        "chuchvara, pelmeni, чучвара",
        "Kichik qo'l chuchvaralari tiniq go'sht bulyonida, qatiq va ukrop bilan.",
        "Bug'doy uni, mol go'shti, piyoz, bulyon, qatiq, ukrop",
        "Gluten (bug'doy), Sut mahsuloti (qatiq)",
        34000,
        12,
        390,
        False,
        False,
        True,
    ),
    (
        "shorva",
        "Ko'za sho'rva (Qo'y go'shtli)",
        "koza shorva, shorpa, куза шурпа, шурпа",
        "Sopol ko'zada sekin qaynatilgan qo'y go'shti, no'xat, sabzi va kartoshkali to'yimli sho'rva.",
        "Qo'y go'shti, no'xat, sabzi, kartoshka, piyoz, ko'katlar",
        "Yo'q",
        38000,
        15,
        420,
        False,
        False,
        True,
    ),
    (
        "shorva",
        "Moshxo'rda",
        "moshxorda, машхурда",
        "Mosh, guruch va mayda go'shtdan tayyorlangan an'anaviy quyuq sho'rva, qatiq bilan.",
        "Mosh, guruch, mol go'shti, sabzi, piyoz, qatiq",
        "Sut mahsuloti (qatiq)",
        30000,
        12,
        370,
        False,
        False,
        True,
    ),
    (
        "salat",
        "Achichuk salati",
        "achichuk, achik chuchuk, ачичук, salat",
        "Yupqa to'g'ralgan shirin pomidor, piyoz va achchiq qalampir — palov va kabob uchun eng yaxshi juftlik.",
        "Pomidor, qizil piyoz, achchiq yashil qalampir, rayhon, tuz",
        "Yo'q",
        16000,
        5,
        85,
        True,
        True,
        True,
    ),
    (
        "salat",
        "Sezar salati (Tovuqli)",
        "sezar, caesar, цезарь",
        "Aysberg salati, grilda pishgan tovuq filesi, krutonlar, parmezan pishlog'i va Sezar sousi.",
        "Tovuq filesi, aysberg salati, parmezan, non krutonlari, Sezar sousi, cherri pomidor",
        "Gluten, Sut mahsuloti, Tuxum",
        38000,
        10,
        420,
        False,
        False,
        True,
    ),
    (
        "salat",
        "Bahor salati (Ko'katli)",
        "bahor salati, kokatli salat, весенний салат",
        "Yangi bodring, pomidor, rediska, ko'k piyoz va limonli zaytun yog'i bilan yengil salat.",
        "Bodring, pomidor, rediska, ko'katlar, zaytun yog'i, limon sharbati",
        "Yo'q",
        20000,
        6,
        110,
        False,
        True,
        True,
    ),
    (
        "salat",
        "Olivye salati",
        "olivye, оливье",
        "Klassik qaynatilgan go'sht, kartoshka, sabzi, tuxum, tuzlangan bodring va mayonezli salat.",
        "Mol go'shti, kartoshka, sabzi, tuxum, no'xat, tuzlangan bodring, mayonez",
        "Tuxum",
        26000,
        8,
        390,
        False,
        False,
        True,
    ),
    (
        "salat",
        "Suzma qatiq (Ko'katli)",
        "suzma, suzma qatiq, сузьма",
        "Sovuq suzma ko'katlar, rayhon va sarimsoq hidi bilan — kaboblar uchun ajoyib qo'shimcha.",
        "Suzma (qatiq), ukrop, kashnich, tuz",
        "Sut mahsuloti",
        14000,
        4,
        140,
        False,
        True,
        True,
    ),
    (
        "pishiriq",
        "Tandir somsa (Go'shtli)",
        "somsa, tandir somsa, goshtli somsa, самса",
        "Tandirga yopib pishirilgan qatlama xamirli, sersuv mol go'shti va piyozli issiq somsa.",
        "Bug'doy uni, mol go'shti, dumba yog'i, piyoz, kunjut",
        "Gluten (bug'doy), Kunjut",
        12000,
        5,
        310,
        False,
        False,
        True,
    ),
    (
        "pishiriq",
        "Tovuq va pishloqli somsa",
        "tovuq somsa, pishloqli somsa, куриная самса",
        "Qarsildoq qatlama xamir ichida mayin tovuq filesi va eritilgan pishloqli somsa.",
        "Bug'doy uni, tovuq filesi, pishloq, piyoz, kunjut",
        "Gluten (bug'doy), Sut mahsuloti, Kunjut",
        11000,
        6,
        290,
        False,
        False,
        True,
    ),
    (
        "pishiriq",
        "Qovoqli somsa",
        "qovoq somsa, qovoqli somsa, самса с тыквой",
        "Shirin qovoq va qovurilgan piyozli yengil tandir somsasi.",
        "Bug'doy uni, qovoq, piyoz, sariyog', kunjut",
        "Gluten (bug'doy), Sut mahsuloti, Kunjut",
        9000,
        5,
        240,
        False,
        True,
        True,
    ),
    (
        "pishiriq",
        "Ko'katli bichak (Ko'k somsa)",
        "kok somsa, bichak, зеленая самса",
        "Ismaloq, jag'-jag' va ko'k piyozli foydali bahorgi pishiriq.",
        "Bug'doy uni, ismaloq, ko'k piyoz, o'simlik yog'i",
        "Gluten (bug'doy)",
        9000,
        5,
        210,
        False,
        True,
        True,
    ),
    (
        "pishiriq",
        "Patir non",
        "non, patir, lepeshka, лепешка, патыр",
        "Sut va sariyog'da qorilgan yumshoq, xushbo'y tandir patir noni.",
        "Bug'doy uni, sut, sariyog', kunjut, sedana",
        "Gluten (bug'doy), Sut mahsuloti, Kunjut",
        8000,
        3,
        290,
        False,
        True,
        True,
    ),
    (
        "pishiriq",
        "Gijda non (Tandir)",
        "gijda, gijda non, obi non, гижда",
        "Qalin chetli, qarsildoq po'stloqli issiq tandir noni.",
        "Bug'doy uni, suv, xamirturush, tuz, kunjut",
        "Gluten (bug'doy), Kunjut",
        7000,
        3,
        260,
        False,
        True,
        True,
    ),
    (
        "pishiriq",
        "Yog'li qatlama",
        "qatlama, yogli qatlama, катлама",
        "Qat-qat qilib sariyog'da qovurilgan issiq va qarsildoq milliy qatlama.",
        "Bug'doy uni, sariyog', tuz",
        "Gluten (bug'doy), Sut mahsuloti",
        14000,
        8,
        380,
        False,
        True,
        True,
    ),
    (
        "pishiriq",
        "Cheburek (Go'shtli)",
        "cheburek, чебурек",
        "Oltinrang qarsildoq xamirda sersuv qiyma go'shtli issiq cheburek.",
        "Bug'doy uni, mol go'shti, piyoz, ko'katlar, o'simlik yog'i",
        "Gluten (bug'doy)",
        15000,
        8,
        340,
        False,
        False,
        True,
    ),
    (
        "pishiriq",
        "Go'shtli xachapuri",
        "xachapuri, хачапури",
        "Pechda pishirilgan yumshoq xamir, suluguni pishlog'i va qiymali issiq xachapuri.",
        "Bug'doy uni, suluguni pishlog'i, mol go'shti, tuxum, sariyog'",
        "Gluten (bug'doy), Sut mahsuloti, Tuxum",
        35000,
        15,
        580,
        False,
        False,
        True,
    ),
    (
        "ichimlik",
        "Ko'k choy (Choynak)",
        "kok choy, choy, зеленый чай, чай",
        "An'anaviy 95-sonli xushbo'y ko'k choy (1 choynak, 700 ml).",
        "Ko'k choy barglari, tozalangan suv",
        "Yo'q",
        10000,
        4,
        0,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Limonli qora choy (Choynak)",
        "qora choy, limon choy, черный чай, чай с лимоном",
        "Yangi kesilgan limon bo'laklari bilan achchiq qora choy (1 choynak, 700 ml).",
        "Qora choy, yangi limon, shakar (alohida)",
        "Yo'q",
        14000,
        4,
        25,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Gazsiz mineral suv (Chortoq 0.5 L)",
        "gazsiz suv, suv, mineral suv, chortoq, вода без газа",
        "Sovutilgan toza gazsiz mineral suv (0.5 litr).",
        "Tabiiy mineral suv",
        "Yo'q",
        6000,
        1,
        0,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Gazli mineral suv (Chortoq 0.5 L)",
        "gazli suv, газированная вода",
        "Sovutilgan gazli Chortoq mineral suvi (0.5 litr).",
        "Gazlangan mineral suv",
        "Yo'q",
        6000,
        1,
        0,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Gazsiz suv (1.5 L)",
        "katta suv, bir yarim litr suv, большая вода",
        "Oilaviy stol uchun katta gazsiz ichimlik suvi (1.5 litr).",
        "Tozalangan ichimlik suvi",
        "Yo'q",
        10000,
        1,
        0,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Ayron (Muzdek)",
        "ayron, chalop, айран",
        "Yalpiz va rayhon bilan tayyorlangan muzdek salqin ayron (350 ml).",
        "Qatiq, mineral suv, yalpiz, tuz",
        "Sut mahsuloti",
        12000,
        3,
        95,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Olcha kompot (1 L)",
        "kompot, olcha kompot, компот",
        "Uyda qaynatilgan shirin-nordon tabiiy olcha kompoti (1 litr grafinda).",
        "Olcha, shakar, tozalangan suv",
        "Yo'q",
        22000,
        3,
        180,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Uy limonadi (Tarxun-Limon)",
        "limonad, tarxun, лимонад, тархун, ichimlik",
        "Yangi tarxun, limon sharbati, yalpiz va muzdek gazlangan suvdan tayyorlangan salqin ichimlik (400 ml).",
        "Tarxun, limon, yalpiz, shakar siropi, gazlangan suv",
        "Yo'q",
        20000,
        5,
        110,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Moxito (Alkogolsiz, 400 ml)",
        "moxito, mojito, мохито",
        "Yangi laym, yalpiz barglari, muz va salqin gazlangan ichimlik.",
        "Laym, yalpiz, shakar siropi, Sprite, muz",
        "Yo'q",
        22000,
        5,
        125,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Yangi apelsin sharbati (300 ml)",
        "apelsin sharbati, sok, fresh, апельсиновый сок",
        "Buyurtma bo'yicha yangi siqilgan 100% tabiiy apelsin sharbati.",
        "Yangi apelsin",
        "Yo'q",
        24000,
        5,
        135,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Coca-Cola (0.5 L)",
        "cola, koka kola, кола, кока-кола",
        "Muzdek Coca-Cola 0.5 litr shisha idishda.",
        "Gazlangan ichimlik",
        "Yo'q",
        12000,
        2,
        210,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Fanta (0.5 L)",
        "fanta, фанта",
        "Muzdek apelsin ta'mli Fanta (0.5 litr).",
        "Gazlangan ichimlik",
        "Yo'q",
        12000,
        2,
        200,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Sprite (0.5 L)",
        "sprite, спрайт",
        "Muzdek limon-laym ta'mli Sprite (0.5 litr).",
        "Gazlangan ichimlik",
        "Yo'q",
        12000,
        2,
        195,
        False,
        True,
        True,
    ),
    (
        "ichimlik",
        "Amerikano / Kapuchino kofe",
        "kofe, amerikano, kapuchino, кофе",
        "Yangi maydalangan donlardan tayyorlangan issiq klassik kofe.",
        "Arabika kofe donlari, suv (kapuchinoda sut)",
        "Sut mahsuloti (kapuchinoda)",
        18000,
        5,
        60,
        False,
        True,
        True,
    ),
    (
        "shirinlik",
        "Asalli Chak-chak",
        "chak-chak, chakchak, чак-чак, shirinlik",
        "Tabiiy tog' asali va yong'oq bilan bezatilgan qarsildoq milliy shirinlik.",
        "Bug'doy uni, tuxum, tabiiy asal, yong'oq",
        "Gluten, Tuxum, Yong'oq, Asal",
        22000,
        5,
        430,
        False,
        True,
        True,
    ),
    (
        "shirinlik",
        "Medovik torti",
        "medovik, tort, медовик, торт",
        "Yumshoq asalli korjlar va qaymoqli kremdan tayyorlangan klassik shirinlik.",
        "Bug'doy uni, asal, qaymoq, tuxum, sariyog'",
        "Gluten, Sut mahsuloti, Tuxum, Asal",
        28000,
        5,
        460,
        False,
        True,
        True,
    ),
    (
        "shirinlik",
        "Pahlava (Yong'oqli)",
        "pahlava, baklava, пахлава",
        "Yupqa qatlamli xamir, yong'oq va asalli sirop bilan pishirilgan sharqona pahlava.",
        "Bug'doy uni, yong'oq, sariyog', asal, shakar",
        "Gluten, Yong'oq, Sut mahsuloti, Asal",
        24000,
        5,
        440,
        False,
        True,
        True,
    ),
    (
        "shirinlik",
        "Mevali assorti (Katta likop)",
        "meva, mevali assorti, фруктовая нарезка",
        "Mavsumiy sarxil mevalar: olma, nok, uzum, banan, apelsin va kivi.",
        "Olma, nok, uzum, banan, apelsin, kivi",
        "Yo'q",
        45000,
        6,
        220,
        False,
        True,
        True,
    ),
    (
        "shirinlik",
        "Muzqaymoq (Plombir, 2 sharik)",
        "muzqaymoq, morojenoe, мороженое",
        "Shokolad yoki karamel siropi bilan tortiladigan qaymoqli muzqaymoq.",
        "Qaymoq, sut, shakar, vanil, shokolad siropi",
        "Sut mahsuloti",
        18000,
        4,
        280,
        False,
        True,
        True,
    ),
]


class RestaurantDB:
    """SQLite ma'lumotlar bazasi bilan ishlash qatlami."""

    def __init__(self, db_path: Path, source_db_path: Optional[Path] = None):
        raw_path = Path(db_path)
        self.db_path, inferred_source = self._resolve_runtime_paths(raw_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._prepare_vercel_db(source_db_path or inferred_source)
        self._init_schema()
        self._seed_if_empty()

    @staticmethod
    def _is_vercel() -> bool:
        return bool(os.getenv("VERCEL"))

    @classmethod
    def _resolve_runtime_paths(cls, db_path: Path) -> tuple[Path, Optional[Path]]:
        """Vercel serverless muhitida faqat o'qiladigan repo yo'lini /tmp ga yo'naltiradi."""
        if not cls._is_vercel():
            return db_path, None

        resolved = db_path if db_path.is_absolute() else (BASE_DIR / db_path)
        try:
            resolved.resolve().relative_to(BASE_DIR.resolve())
            is_inside_repo = True
        except ValueError:
            is_inside_repo = False

        if is_inside_repo or not db_path.is_absolute():
            return Path("/tmp") / resolved.name, resolved
        return db_path, None

    def _prepare_vercel_db(self, source_db_path: Optional[Path] = None) -> None:
        """Vercel'da repodagi boshlang'ich .db fayl mavjud bo'lsa /tmp ga nusxalaydi."""
        if not self._is_vercel():
            return
        if self.db_path.exists() and self.db_path.stat().st_size > 0:
            return

        candidates: list[Path] = []
        if source_db_path is not None:
            candidates.append(Path(source_db_path))
        elif self.db_path.parent == Path("/tmp"):
            candidates.append(BASE_DIR / "data" / self.db_path.name)
            candidates.append(BASE_DIR / self.db_path.name)

        for src in candidates:
            if src.exists() and src.is_file() and src.resolve() != self.db_path.resolve():
                shutil.copy2(src, self.db_path)
                os.chmod(self.db_path, self.db_path.stat().st_mode | stat.S_IWUSR | stat.S_IRUSR)
                break

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    slug TEXT NOT NULL UNIQUE,
                    sort_order INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS menu_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category_id INTEGER NOT NULL REFERENCES categories(id),
                    name TEXT NOT NULL,
                    aliases TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL,
                    ingredients TEXT NOT NULL,
                    allergens TEXT NOT NULL DEFAULT 'Yo''q',
                    price INTEGER NOT NULL,
                    prep_time_min INTEGER NOT NULL DEFAULT 15,
                    calories INTEGER NOT NULL DEFAULT 0,
                    is_spicy INTEGER NOT NULL DEFAULT 0,
                    is_vegetarian INTEGER NOT NULL DEFAULT 0,
                    is_available INTEGER NOT NULL DEFAULT 1,
                    upsell_ids TEXT NOT NULL DEFAULT '[]'
                );

                CREATE TABLE IF NOT EXISTS cart_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    table_number INTEGER NOT NULL DEFAULT 1,
                    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
                    quantity INTEGER NOT NULL DEFAULT 1,
                    notes TEXT NOT NULL DEFAULT '',
                    UNIQUE(session_id, menu_item_id)
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    table_number INTEGER NOT NULL,
                    total_amount INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'new',
                    customer_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                );

                CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                    menu_item_id INTEGER NOT NULL REFERENCES menu_items(id),
                    item_name TEXT NOT NULL,
                    unit_price INTEGER NOT NULL,
                    quantity INTEGER NOT NULL,
                    subtotal INTEGER NOT NULL,
                    notes TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS conversation_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                );
                """
            )

    def _seed_if_empty(self) -> None:
        with self._connect() as conn:
            slug_to_id: dict[str, int] = {}
            for name, slug, sort_order in SEED_CATEGORIES:
                conn.execute(
                    "INSERT OR IGNORE INTO categories (name, slug, sort_order) VALUES (?, ?, ?)",
                    (name, slug, sort_order),
                )
            for row in conn.execute("SELECT id, slug FROM categories").fetchall():
                slug_to_id[row["slug"]] = int(row["id"])

            name_to_id: dict[str, int] = {}
            for row in conn.execute("SELECT id, name FROM menu_items").fetchall():
                name_to_id[row["name"]] = int(row["id"])

            for row in SEED_MENU_ITEMS:
                (
                    cat_slug,
                    name,
                    aliases,
                    desc,
                    ingredients,
                    allergens,
                    price,
                    prep,
                    cal,
                    spicy,
                    veg,
                    avail,
                ) = row
                if name in name_to_id:
                    continue
                cur = conn.execute(
                    """
                    INSERT INTO menu_items (
                        category_id, name, aliases, description, ingredients,
                        allergens, price, prep_time_min, calories,
                        is_spicy, is_vegetarian, is_available
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        slug_to_id[cat_slug],
                        name,
                        aliases,
                        desc,
                        ingredients,
                        allergens,
                        price,
                        prep,
                        cal,
                        int(spicy),
                        int(veg),
                        int(avail),
                    ),
                )
                name_to_id[name] = int(cur.lastrowid)

            # Mantiqiy upsell juftliklarini ulash
            upsell_map = {
                "To'y oshi (Palov)": ["Achichuk salati", "Ko'k choy (Choynak)", "Patir non"],
                "Qozon kabob": ["Achichuk salati", "Uy limonadi (Tarxun-Limon)", "Patir non"],
                "Qo'l lag'mon": ["Ko'k choy (Choynak)", "Tandir somsa (Go'shtli)"],
                "Manti (5 dona)": ["Ko'k choy (Choynak)", "Achichuk salati"],
                "Norin": ["Ko'k choy (Choynak)", "Gazsiz mineral suv (Chortoq 0.5 L)"],
                "Dimlama": ["Patir non", "Achichuk salati", "Ko'k choy (Choynak)"],
                "Jiz-biz (Qo'y go'shti)": ["Suzma qatiq (Ko'katli)", "Patir non", "Gazli mineral suv (Chortoq 0.5 L)"],
                "Xonim (5 dona)": ["Ayron (Muzdek)", "Ko'k choy (Choynak)"],
                "Qiyma shashlik": ["Achichuk salati", "Patir non", "Coca-Cola (0.5 L)"],
                "Jaz shashlik (Mol go'shti)": ["Achichuk salati", "Patir non", "Limonli qora choy (Choynak)"],
                "Tovuq qanotcha shashlik": ["Uy limonadi (Tarxun-Limon)", "Sezar salati (Tovuqli)"],
                "Qo'y qovurg'a shashlik": ["Suzma qatiq (Ko'katli)", "Gijda non (Tandir)", "Gazli mineral suv (Chortoq 0.5 L)"],
                "Mastava": ["Patir non", "Tandir somsa (Go'shtli)"],
                "Chuchvara sho'rva": ["Patir non", "Ko'k choy (Choynak)"],
                "Ko'za sho'rva (Qo'y go'shtli)": ["Gijda non (Tandir)", "Ko'k choy (Choynak)"],
                "Ko'k choy (Choynak)": ["Asalli Chak-chak", "Medovik torti", "Pahlava (Yong'oqli)"],
                "Limonli qora choy (Choynak)": ["Medovik torti", "Asalli Chak-chak", "Pahlava (Yong'oqli)"],
                "Amerikano / Kapuchino kofe": ["Medovik torti", "Pahlava (Yong'oqli)"],
            }
            for item_name, pair_names in upsell_map.items():
                item_id = name_to_id.get(item_name)
                if not item_id:
                    continue
                pair_ids = [name_to_id[p] for p in pair_names if p in name_to_id]
                conn.execute(
                    "UPDATE menu_items SET upsell_ids = ? WHERE id = ? AND upsell_ids = '[]'",
                    (json.dumps(pair_ids), item_id),
                )

    @staticmethod
    def _row_to_menu_item(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "category_id": row["category_id"],
            "category_name": row["category_name"],
            "name": row["name"],
            "aliases": row["aliases"],
            "description": row["description"],
            "ingredients": row["ingredients"],
            "allergens": row["allergens"],
            "price": row["price"],
            "prep_time_min": row["prep_time_min"],
            "calories": row["calories"],
            "is_spicy": bool(row["is_spicy"]),
            "is_vegetarian": bool(row["is_vegetarian"]),
            "is_available": bool(row["is_available"]),
            "upsell_ids": json.loads(row["upsell_ids"] or "[]"),
        }

    def get_categories(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, slug, sort_order FROM categories ORDER BY sort_order ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def list_menu_items(
        self,
        category_slug: Optional[str] = None,
        only_available: bool = False,
        query: Optional[str] = None,
    ) -> list[dict]:
        sql = """
            SELECT m.*, c.name AS category_name, c.slug AS category_slug
            FROM menu_items m
            JOIN categories c ON c.id = m.category_id
            WHERE 1=1
        """
        params: list = []
        if category_slug:
            sql += " AND c.slug = ?"
            params.append(category_slug)
        if only_available:
            sql += " AND m.is_available = 1"
        sql += " ORDER BY c.sort_order ASC, m.id ASC"

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()

        items = [self._row_to_menu_item(r) for r in rows]
        if query:
            q = query.strip().lower()
            items = [
                item
                for item in items
                if q in item["name"].lower()
                or q in item["aliases"].lower()
                or q in item["description"].lower()
                or q in item["ingredients"].lower()
                or q in item["category_name"].lower()
            ]
        return items

    def get_menu_item(self, item_id: int) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT m.*, c.name AS category_name
                FROM menu_items m
                JOIN categories c ON c.id = m.category_id
                WHERE m.id = ?
                """,
                (item_id,),
            ).fetchone()
            return self._row_to_menu_item(row) if row else None

    def set_item_availability(self, item_id: int, is_available: bool) -> Optional[dict]:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE menu_items SET is_available = ? WHERE id = ?",
                (int(is_available), item_id),
            )
            if cur.rowcount == 0:
                return None
        return self.get_menu_item(item_id)

    def get_cart(self, session_id: str, table_number: int = 1) -> dict:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT ci.menu_item_id, ci.quantity, ci.notes, ci.table_number,
                       m.name, m.price
                FROM cart_items ci
                JOIN menu_items m ON m.id = ci.menu_item_id
                WHERE ci.session_id = ?
                ORDER BY ci.id ASC
                """,
                (session_id,),
            ).fetchall()

        items = []
        total = 0
        count = 0
        resolved_table = table_number
        for r in rows:
            resolved_table = r["table_number"]
            subtotal = r["price"] * r["quantity"]
            total += subtotal
            count += r["quantity"]
            items.append(
                {
                    "menu_item_id": r["menu_item_id"],
                    "name": r["name"],
                    "unit_price": r["price"],
                    "quantity": r["quantity"],
                    "subtotal": subtotal,
                    "notes": r["notes"],
                }
            )
        return {
            "session_id": session_id,
            "table_number": resolved_table,
            "items": items,
            "total_amount": total,
            "item_count": count,
        }

    def add_to_cart(
        self,
        session_id: str,
        menu_item_id: int,
        quantity: int = 1,
        table_number: int = 1,
        notes: str = "",
    ) -> tuple[bool, str, dict]:
        item = self.get_menu_item(menu_item_id)
        if not item:
            return False, "Bunday taom menyuda topilmadi.", self.get_cart(session_id, table_number)
        if not item["is_available"]:
            return (
                False,
                f"Kechirasiz, '{item['name']}' hozircha tugagan (stop-listda).",
                self.get_cart(session_id, table_number),
            )
        if quantity <= 0:
            return self.remove_from_cart(session_id, menu_item_id, quantity=None, table_number=table_number)

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, quantity FROM cart_items WHERE session_id = ? AND menu_item_id = ?",
                (session_id, menu_item_id),
            ).fetchone()
            if existing:
                new_qty = existing["quantity"] + quantity
                conn.execute(
                    "UPDATE cart_items SET quantity = ?, table_number = ?, notes = CASE WHEN ? != '' THEN ? ELSE notes END WHERE id = ?",
                    (new_qty, table_number, notes, notes, existing["id"]),
                )
            else:
                conn.execute(
                    "INSERT INTO cart_items (session_id, table_number, menu_item_id, quantity, notes) VALUES (?, ?, ?, ?, ?)",
                    (session_id, table_number, menu_item_id, quantity, notes),
                )
        return (
            True,
            f"'{item['name']}' ({quantity} dona) savatchaga qo'shildi.",
            self.get_cart(session_id, table_number),
        )

    def set_cart_item_quantity(
        self,
        session_id: str,
        menu_item_id: int,
        quantity: int,
        table_number: int = 1,
        notes: str = "",
    ) -> tuple[bool, str, dict]:
        if quantity <= 0:
            return self.remove_from_cart(session_id, menu_item_id, quantity=None, table_number=table_number)
        item = self.get_menu_item(menu_item_id)
        if not item:
            return False, "Taom topilmadi.", self.get_cart(session_id, table_number)
        if not item["is_available"]:
            return False, f"'{item['name']}' hozircha tugagan.", self.get_cart(session_id, table_number)

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM cart_items WHERE session_id = ? AND menu_item_id = ?",
                (session_id, menu_item_id),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE cart_items SET quantity = ?, table_number = ?, notes = ? WHERE id = ?",
                    (quantity, table_number, notes, existing["id"]),
                )
            else:
                conn.execute(
                    "INSERT INTO cart_items (session_id, table_number, menu_item_id, quantity, notes) VALUES (?, ?, ?, ?, ?)",
                    (session_id, table_number, menu_item_id, quantity, notes),
                )
        return True, f"'{item['name']}' soni {quantity} ta qilib yangilandi.", self.get_cart(session_id, table_number)

    def remove_from_cart(
        self,
        session_id: str,
        menu_item_id: int,
        quantity: Optional[int] = None,
        table_number: int = 1,
    ) -> tuple[bool, str, dict]:
        item = self.get_menu_item(menu_item_id)
        item_name = item["name"] if item else f"#{menu_item_id}"
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, quantity FROM cart_items WHERE session_id = ? AND menu_item_id = ?",
                (session_id, menu_item_id),
            ).fetchone()
            if not existing:
                return False, f"'{item_name}' savatchada yo'q.", self.get_cart(session_id, table_number)
            if quantity is None or existing["quantity"] <= quantity:
                conn.execute("DELETE FROM cart_items WHERE id = ?", (existing["id"],))
                msg = f"'{item_name}' savatchadan olib tashlandi."
            else:
                new_qty = existing["quantity"] - quantity
                conn.execute("UPDATE cart_items SET quantity = ? WHERE id = ?", (new_qty, existing["id"]))
                msg = f"'{item_name}' dan {quantity} dona olib tashlandi (qoldi: {new_qty})."
        return True, msg, self.get_cart(session_id, table_number)

    def clear_cart(self, session_id: str, table_number: int = 1) -> dict:
        with self._connect() as conn:
            conn.execute("DELETE FROM cart_items WHERE session_id = ?", (session_id,))
        return self.get_cart(session_id, table_number)

    def confirm_order(
        self, session_id: str, table_number: int = 1, customer_note: str = ""
    ) -> tuple[bool, str, Optional[dict]]:
        cart = self.get_cart(session_id, table_number)
        if not cart["items"]:
            return False, "Savatchangiz bo'sh. Avval taom tanlang.", None

        # Buyurtma tasdiqlanishidan oldin stop-list qayta tekshiriladi
        for ci in cart["items"]:
            menu_item = self.get_menu_item(ci["menu_item_id"])
            if not menu_item or not menu_item["is_available"]:
                return (
                    False,
                    f"Kechirasiz, '{ci['name']}' hozirgina tugab qoldi. Uni savatchadan olib tashlang.",
                    None,
                )

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO orders (session_id, table_number, total_amount, status, customer_note)
                VALUES (?, ?, ?, 'new', ?)
                """,
                (session_id, cart["table_number"], cart["total_amount"], customer_note),
            )
            order_id = int(cur.lastrowid)
            for ci in cart["items"]:
                conn.execute(
                    """
                    INSERT INTO order_items (order_id, menu_item_id, item_name, unit_price, quantity, subtotal, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        ci["menu_item_id"],
                        ci["name"],
                        ci["unit_price"],
                        ci["quantity"],
                        ci["subtotal"],
                        ci["notes"],
                    ),
                )
            conn.execute("DELETE FROM cart_items WHERE session_id = ?", (session_id,))

        order = self.get_order(order_id)
        return True, f"Buyurtma #{order_id} oshxonaga yuborildi!", order

    def _hydrate_order(self, conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
        order = dict(row)
        items = conn.execute(
            """
            SELECT oi.*, COALESCE(m.prep_time_min, 15) AS prep_time_min
            FROM order_items oi
            LEFT JOIN menu_items m ON m.id = oi.menu_item_id
            WHERE oi.order_id = ?
            ORDER BY oi.id ASC
            """,
            (row["id"],),
        ).fetchall()
        item_dicts = [dict(i) for i in items]
        order["items"] = item_dicts
        estimated_minutes = max((int(i["prep_time_min"]) for i in item_dicts), default=15)
        order["estimated_minutes"] = estimated_minutes
        try:
            created_dt = datetime.strptime(order["created_at"], "%Y-%m-%d %H:%M:%S")
        except Exception:
            created_dt = datetime.now()
        created_ts_ms = int(created_dt.timestamp() * 1000)
        order["created_ts_ms"] = created_ts_ms
        order["ready_ts_ms"] = created_ts_ms + estimated_minutes * 60 * 1000
        return order

    def get_order(self, order_id: int) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            if not row:
                return None
            return self._hydrate_order(conn, row)

    def list_orders(
        self,
        limit: int = 50,
        session_id: Optional[str] = None,
        table_number: Optional[int] = None,
    ) -> list[dict]:
        with self._connect() as conn:
            conditions = []
            params: list[object] = []
            if session_id:
                conditions.append("session_id = ?")
                params.append(session_id)
            if table_number is not None:
                conditions.append("table_number = ?")
                params.append(table_number)
            where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            params.append(limit)
            rows = conn.execute(
                f"SELECT * FROM orders {where_sql} ORDER BY id DESC LIMIT ?",
                tuple(params),
            ).fetchall()
            return [self._hydrate_order(conn, row) for row in rows]

    def update_order_status(self, order_id: int, status: str) -> Optional[dict]:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE orders SET status = ? WHERE id = ?", (status, order_id)
            )
            if cur.rowcount == 0:
                return None
        return self.get_order(order_id)

    def append_chat_log(self, session_id: str, role: str, content: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO conversation_logs (session_id, role, content) VALUES (?, ?, ?)",
                (session_id, role, content),
            )

    def get_chat_history(self, session_id: str, limit: int = 100) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT role, content, created_at FROM conversation_logs
                WHERE session_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def list_conversations(self, limit: int = 20) -> list[dict]:
        with self._connect() as conn:
            sessions = conn.execute(
                """
                SELECT session_id, MAX(id) AS last_id, MAX(created_at) AS last_time
                FROM conversation_logs
                GROUP BY session_id
                ORDER BY last_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            result = []
            for s in sessions:
                sid = s["session_id"]
                msgs = conn.execute(
                    """
                    SELECT role, content, created_at FROM conversation_logs
                    WHERE session_id = ?
                    ORDER BY id ASC
                    """,
                    (sid,),
                ).fetchall()
                order_row = conn.execute(
                    "SELECT table_number FROM orders WHERE session_id = ? ORDER BY id DESC LIMIT 1",
                    (sid,),
                ).fetchone()
                cart_row = conn.execute(
                    "SELECT table_number FROM cart_items WHERE session_id = ? LIMIT 1",
                    (sid,),
                ).fetchone()
                table_num = (
                    order_row["table_number"]
                    if order_row
                    else (cart_row["table_number"] if cart_row else None)
                )
                result.append(
                    {
                        "session_id": sid,
                        "table_number": table_num,
                        "last_time": s["last_time"],
                        "messages": [dict(m) for m in msgs],
                    }
                )
            return result
