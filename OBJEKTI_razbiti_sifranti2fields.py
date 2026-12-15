# -*- coding: utf-8 -*-
"""
Izdela kodirane domene iz razbitih šifrantov in jih dodeli stolpcem v ODSEK_n.

Za vsak ODSEK_n (n = 1..9) v ODSEKI_GDB:
    KONCESIJA_n      -> domena KONCESIJA_n      code = ID_KONCESIJA_short, desc = OPIS
    ODSEK_VP_n       -> domena ODSEK_VP_n       code = ID_VP,              desc = NAZIV
    UPRAVLJALEC_n    -> domena UPRAVLJALEC_n    code = ID_UPRAVLJALEC,     desc = UPRAVLJALEC
    VRSTA_OMREZJA_n  -> domena VRSTA_OMREZJA_n  code = ID_VRSOMR,          desc = OPIS
in domeno dodeli ustreznemu stolpcu v ODSEK_n (glej TARGET v PRAVILA).

ID_KONCESIJA_short se izračuna v KONCESIJA_n kot SHORT kopija ID_KONCESIJA.

Domene se ustvarijo v geodatabazi, kjer je ODSEK_n (domene so vezane na GDB).
Če domena že obstaja, se njene vrednosti zamenjajo z novimi.

PRED ZAGONOM:
  - nastavi poti ODSEKI_GDB in SIFRANTI_GDB,
  - preveri TARGET imena stolpcev v ODSEK_n,
  - zapri mape/tabele v ArcGIS Pro, ki uporabljajo ODSEK_n (potreben je ekskluzivni zaklep),
  - najprej poženi z DRY_RUN = True in preglej izpis.
"""
import re
import arcpy

# ---------------------------------------------------------------------------
# NASTAVITVE
# ---------------------------------------------------------------------------
ODSEKI_GDB = r"D:\zoblak\projekti\Petrol\podatki_objekti\objekti.gdb"
SIFRANTI_GDB = r"D:\zoblak\projekti\Petrol\podatki_odseki_razbiti_sifranti\ODSEKI_razbiti_sifranti.gdb"

# (predpona šifranta, code polje, description polje, ciljni stolpec v ODSEK_n)
PRAVILA = [
    ("KONCESIJA",     "ID_KONCESIJA_short", "OPIS",        "ID_KONCESIJA"),
    ("ODSEK_VP",      "ID_VP",              "NAZIV",       "ID_VP"),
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


def field_map(table):
    return {f.name.upper(): f for f in arcpy.ListFields(table)}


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
    if SHORT_SRC_FIELD.upper() not in fm:
        raise ValueError("{}: ni polja {}".format(table, SHORT_SRC_FIELD))
    if SHORT_FIELD.upper() not in fm:
        print("    + dodajam polje {} (SHORT)".format(SHORT_FIELD))
        if not DRY_RUN:
            arcpy.management.AddField(table, SHORT_FIELD, "SHORT")
    if DRY_RUN:
        return
    bad = []
    with arcpy.da.UpdateCursor(table, [SHORT_SRC_FIELD, SHORT_FIELD]) as cur:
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
    existing = {d.name.upper(): d for d in arcpy.da.ListDomains(ODSEKI_GDB)}
    d = existing.get(name.upper())
    if d is None:
        print("    + ustvarjam domeno {} ({}) z {} vrednostmi".format(name, dtype, len(codes)))
        if DRY_RUN:
            return
        arcpy.management.CreateDomain(ODSEKI_GDB, name, desc, dtype, "CODED")
    else:
        if d.domainType != "CodedValue":
            raise RuntimeError("Domena {} obstaja, a ni CODED.".format(name))
        old = list((d.codedValues or {}).keys())
        print("    ~ domena {} obstaja: menjam {} -> {} vrednosti".format(name, len(old), len(codes)))
        if DRY_RUN:
            return
        if old:
            arcpy.management.DeleteCodedValueFromDomain(ODSEKI_GDB, name, old)
    for c, ds in codes:
        arcpy.management.AddCodedValueToDomain(ODSEKI_GDB, name, c, ds)


def main():
    arcpy.env.workspace = ODSEKI_GDB
    odseki = sorted(
        (int(m.group(1)), fc)
        for fc in (arcpy.ListFeatureClasses("ODSEK_*") or [])
        for m in [re.fullmatch(r"ODSEK_(\d+)", fc, re.I)] if m)
    if not odseki:
        raise RuntimeError("V {} ni ODSEK_n feature classov.".format(ODSEKI_GDB))

    print("{}Najdeni: {}".format("[DRY RUN] " if DRY_RUN else "", ", ".join(f for _, f in odseki)))
    errors = []

    for n, fc in odseki:
        fc_path = ODSEKI_GDB + "\\" + fc
        fc_fields = field_map(fc_path)
        print("\n== {}".format(fc))

        for prefix, code_f, desc_f, target in PRAVILA:
            dom_name = "{}_{}".format(prefix, n)
            src_table = SIFRANTI_GDB + "\\" + dom_name
            try:
                if not arcpy.Exists(src_table):
                    raise RuntimeError("šifrant {} ne obstaja".format(dom_name))
                tf = fc_fields.get(target.upper())
                if tf is None:
                    raise RuntimeError("{} nima stolpca {} (obstajajo: {})".format(
                        fc, target, ", ".join(f.name for f in fc_fields.values())))
                dtype = DOMAIN_TYPE.get(tf.type)
                if dtype is None:
                    raise RuntimeError("tip stolpca {} ({}) ni podprt".format(target, tf.type))

                print("  {} -> {}.{}".format(dom_name, fc, tf.name))
                if prefix.upper() == SHORT_TABLE_PREFIX.upper():
                    compute_short(src_table)

                sf = field_map(src_table)
                for f in (code_f, desc_f):
                    if f.upper() not in sf and not (DRY_RUN and f.upper() == SHORT_FIELD.upper()):
                        raise RuntimeError("{} nima polja {}".format(dom_name, f))

                if DRY_RUN and code_f.upper() not in sf:
                    codes, skipped = [], 0
                else:
                    codes, skipped = read_codes(src_table, code_f, desc_f, tf.type)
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
