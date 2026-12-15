# -*- coding: utf-8 -*-
"""
Izdela kodirane domene iz razbitih šifrantov in jih dodeli stolpcem v OBJEKT_n.

Za vsak OBJEKT_n v TARGET_GDB:
    KONCESIJA_n      -> domena KONCESIJA_n      code = ID_KONCESIJA_short, desc = OPIS
    OBJEKT_VRSTA_n   -> domena OBJEKT_VRSTA_n   code = ID_VRSTA,           desc = NAZIV
    UPRAVLJALEC_n    -> domena UPRAVLJALEC_n    code = ID_UPRAVLJALEC,     desc = UPRAVLJALEC
    VRSTA_OMREZJA_n  -> domena VRSTA_OMREZJA_n  code = ID_VRSOMR,          desc = OPIS

Imena polj se primerjajo brez razlik v velikih/malih črkah in podčrtajih
(ID_VRSOMR == IDVRSOMR).
in domeno dodeli ustreznemu stolpcu v OBJEKT_n (glej TARGET v PRAVILA).

ID_KONCESIJA_short se izračuna v KONCESIJA_n kot SHORT kopija ID_KONCESIJA.

Domene se ustvarijo v geodatabazi, kjer je OBJEKT_n (domene so vezane na GDB).
Če domena že obstaja, se njene vrednosti zamenjajo z novimi.

PRED ZAGONOM:
  - nastavi poti TARGET_GDB in SIFRANTI_GDB,
  - preveri predpone šifrantov in imena ciljnih stolpcev v PRAVILA,
  - zapri mape/tabele v ArcGIS Pro, ki uporabljajo OBJEKT_n (potreben je ekskluzivni zaklep),
  - najprej poženi z DRY_RUN = True in preglej izpis.
"""
import re
import arcpy

# ---------------------------------------------------------------------------
# NASTAVITVE
# ---------------------------------------------------------------------------
TARGET_GDB = r"D:\zoblak\projekti\Petrol\podatki_objekti\objekti.gdb" # spremenimo na lokacijo kjer se nahajajo vertikale za objekte
SIFRANTI_GDB = r"D:\zoblak\projekti\Petrol\podatki_objekti_razbiti_sifranti.gdb" # spremenimo na lokacijo kjer so razbiti sifranti

FC_PREFIX = "OBJEKT"   # feature classi OBJEKT_1, OBJEKT_2, ...

# (predpona šifranta, code polje, description polje, ciljni stolpec v OBJEKT_n)
# Šifrant za n-ti objekt je <predpona>_n v SIFRANTI_GDB.
PRAVILA = [
    ("KONCESIJA",     "ID_KONCESIJA_short", "OPIS",        "ID_KONCESIJA"),
    ("OBJEKT_VRSTA",  "ID_VRSTA",           "NAZIV",       "ID_VRSTA"),
    ("UPRAVLJALEC",   "ID_UPRAVLJALEC",     "UPRAVLJALEC", "ID_UPRAVLJALEC"),
    ("VRSTA_OMREZJA", "ID_VRSOMR",          "OPIS",        "ID_VRSOMR"),
]

# ID_KONCESIJA_short: iz katerega polja in v katerem šifrantu
SHORT_SRC_FIELD = "ID_KONCESIJA"
SHORT_FIELD = "ID_KONCESIJA_short"
SHORT_TABLE_PREFIX = "KONCESIJA"

DRY_RUN = False   # True = samo izpiše, kaj bi naredil; False = dejansko izvede
# ---------------------------------------------------------------------------

DOMAIN_TYPE = {"SmallInteger": "SHORT", "Integer": "LONG", "BigInteger": "BIGINTEGER",
               "String": "TEXT", "Double": "DOUBLE", "Single": "FLOAT", "Date": "DATE"}
SHORT_MIN, SHORT_MAX = -32768, 32767


def norm(name):
    """Ime polja brez velikih/malih črk in podčrtajev (ID_VRSOMR == IDVRSOMR)."""
    return name.upper().replace("_", "")


def field_map(table):
    return {norm(f.name): f for f in arcpy.ListFields(table)}


def cast(value, ftype):
    """Pretvori kodo v tip ciljnega polja."""
    if ftype in ("SmallInteger", "Integer", "BigInteger"):
        return int(float(value))
    if ftype in ("Double", "Single"):
        return float(value)
    return str(value).strip()


def compute_short(table):
    """V šifrantu KONCESIJA_n doda/izračuna ID_KONCESIJA_short (SHORT)."""
    fm = field_map(table)
    if norm(SHORT_SRC_FIELD) not in fm:
        raise ValueError("{}: ni polja {}".format(table, SHORT_SRC_FIELD))
    src_name = fm[norm(SHORT_SRC_FIELD)].name
    short_f = fm.get(norm(SHORT_FIELD))
    if short_f is not None and short_f.type != "SmallInteger":
        raise RuntimeError("{}: polje {} obstaja, a je tipa {} (ne SHORT)".format(
            table, short_f.name, short_f.type))
    short_name = short_f.name if short_f is not None else SHORT_FIELD
    if short_f is None:
        print("    + dodajam polje {} (SHORT)".format(SHORT_FIELD))
        if not DRY_RUN:
            arcpy.management.AddField(table, SHORT_FIELD, "SHORT")
    if DRY_RUN:
        return
    bad = []
    with arcpy.da.UpdateCursor(table, [src_name, short_name]) as cur:
        for src, _ in cur:
            if src is None or str(src).strip() == "":
                cur.updateRow([src, None])
                continue
            v = int(float(src))
            if not SHORT_MIN <= v <= SHORT_MAX:
                bad.append(v)
                v = None
            cur.updateRow([src, v])
    if bad:
        arcpy.AddWarning("    ! vrednosti izven obsega SHORT (pustil NULL): {}".format(bad))
    print("    = {} izračunan".format(SHORT_FIELD))


def read_codes(table, code_f, desc_f, target_type):
    codes, seen, skipped = [], set(), 0
    with arcpy.da.SearchCursor(table, [code_f, desc_f]) as cur:
        for code, desc in cur:
            if code is None or str(code).strip() == "":
                skipped += 1
                continue
            c = cast(code, target_type)
            if c in seen:
                skipped += 1
                continue
            seen.add(c)
            codes.append((c, "" if desc is None else str(desc).strip()))
    return codes, skipped


def build_domain(name, desc, dtype, codes):
    existing = {d.name.upper(): d for d in arcpy.da.ListDomains(TARGET_GDB)}
    d = existing.get(name.upper())
    if d is None:
        print("    + ustvarjam domeno {} ({}) z {} vrednostmi".format(name, dtype, len(codes)))
        if DRY_RUN:
            return
        arcpy.management.CreateDomain(TARGET_GDB, name, desc, dtype, "CODED")
    else:
        if d.domainType != "CodedValue":
            raise RuntimeError("Domena {} obstaja, a ni CODED.".format(name))
        old = list((d.codedValues or {}).keys())
        print("    ~ domena {} obstaja: menjam {} -> {} vrednosti".format(name, len(old), len(codes)))
        if DRY_RUN:
            return
        if old:
            arcpy.management.DeleteCodedValueFromDomain(TARGET_GDB, name, old)
    for c, ds in codes:
        arcpy.management.AddCodedValueToDomain(TARGET_GDB, name, c, ds)


def main():
    arcpy.env.workspace = TARGET_GDB
    objekti = sorted(
        (int(m.group(1)), fc)
        for fc in (arcpy.ListFeatureClasses(FC_PREFIX + "_*") or [])
        for m in [re.fullmatch(re.escape(FC_PREFIX) + r"_(\d+)", fc, re.I)] if m)
    if not objekti:
        raise RuntimeError("V {} ni {}_n feature classov.".format(TARGET_GDB, FC_PREFIX))

    print("{}Najdeni: {}".format("[DRY RUN] " if DRY_RUN else "", ", ".join(f for _, f in objekti)))
    errors = []

    for n, fc in objekti:
        fc_path = TARGET_GDB + "\\" + fc
        fc_fields = field_map(fc_path)
        print("\n== {}".format(fc))

        for prefix, code_f, desc_f, target in PRAVILA:
            dom_name = "{}_{}".format(prefix, n)
            src_table = SIFRANTI_GDB + "\\" + dom_name
            try:
                if not arcpy.Exists(src_table):
                    raise RuntimeError("šifrant {} ne obstaja".format(dom_name))
                tf = fc_fields.get(norm(target))
                if tf is None:
                    raise RuntimeError("{} nima stolpca {} (obstajajo: {})".format(
                        fc, target, ", ".join(f.name for f in fc_fields.values())))
                dtype = DOMAIN_TYPE.get(tf.type)
                if dtype is None:
                    raise RuntimeError("tip stolpca {} ({}) ni podprt".format(target, tf.type))

                print("  {} -> {}.{} ({})".format(dom_name, fc, tf.name, tf.type))
                if prefix.upper() == SHORT_TABLE_PREFIX.upper() and tf.type != "SmallInteger":
                    print("    ! {}.{} je tipa {}, ne SHORT – domena bo tipa {}, "
                          "ker mora tip domene ustrezati stolpcu".format(fc, tf.name, tf.type, dtype))
                if prefix.upper() == SHORT_TABLE_PREFIX.upper():
                    compute_short(src_table)

                sf = field_map(src_table)
                for f in (code_f, desc_f):
                    if norm(f) not in sf and not (DRY_RUN and norm(f) == norm(SHORT_FIELD)):
                        raise RuntimeError("{} nima polja {} (obstajajo: {})".format(
                            dom_name, f, ", ".join(x.name for x in sf.values())))

                if DRY_RUN and norm(code_f) not in sf:
                    codes, skipped = [], 0
                else:
                    codes, skipped = read_codes(src_table, sf[norm(code_f)].name,
                                                sf[norm(desc_f)].name, tf.type)
                if skipped:
                    print("    (preskočenih praznih/podvojenih kod: {})".format(skipped))

                build_domain(dom_name, "{} ({})".format(prefix, n), dtype, codes)

                print("    > dodeljujem domeno stolpcu {}".format(tf.name))
                if not DRY_RUN:
                    arcpy.management.AssignDomainToField(fc_path, tf.name, dom_name)
            except Exception as e:
                msg = "{} / {}: {}".format(fc, dom_name, e)
                arcpy.AddWarning("  ! " + msg)
                print("  ! " + msg)
                errors.append(msg)

    print("\nKončano{}.".format(" (DRY RUN – nič ni bilo spremenjeno)" if DRY_RUN else ""))
    if errors:
        print("Napake ({}):".format(len(errors)))
        for e in errors:
            print("  - " + e)


if __name__ == "__main__":
    main()
