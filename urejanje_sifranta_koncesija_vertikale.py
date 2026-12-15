# -*- coding: utf-8 -*-
"""
Pripravi tabelo za FME fanout po ID_VRSOMR.

Iz KONCESIJA_VERTIKALE (en stolpec na vrsto omrežja) naredi NOVO tabelo
KONCESIJA_VRSOMR, kjer je ena vrstica = koncesija + ena vrsta omrežja,
ID_VRSOMR pa je celo število (1 vrednost na vrstico) -> primerno za Fanout.

    KONCESIJA_VERTIKALE                        KONCESIJA_VRSOMR
    ID | OPIS      | plin | daljinsko | elek   ID | OPIS      | VRSTA     | ID_VRSOMR
    6  | ŠTORE ZGO | x    | x         | x  ->  6  | ŠTORE ZGO | plin      | 1
                                               6  | ŠTORE ZGO | daljinsko | 2
                                               6  | ŠTORE ZGO | elektrika | 4

Kode: plin=1, daljinsko=2, sanitarna_voda=3, elektrika=4, kanal=5,
      vodov=6, ind_vod=7, komp_zrak=8, UNP=9, javna_r=10

Original KONCESIJA_VERTIKALE se samo bere. Pred tem se naredi še varnostna
kopija KONCESIJA_VERTIKALE_KOPIJA (če še ne obstaja).

Zaženi v ArcGIS Pro (Python okno / notebook) ali s propy.bat.
"""
import arcpy

# ---------------------------------------------------------------------------
# NASTAVITVE
# ---------------------------------------------------------------------------
GDB = r"D:\zoblak\projekti\Petrol\podatki\koncesija_vertikale\vertikale.gdb" # spremenimo pot
IN_TABLE = GDB + r"\KONCESIJA_VERTIKALE"
BACKUP_TABLE = GDB + r"\KONCESIJA_VERTIKALE_KOPIJA"   # None = brez varnostne kopije
OUT_TABLE = GDB + r"\KONCESIJA_VRSOMR"                # tabela za FME

KEY_FIELDS = ["ID_KONCESIJA", "OPIS"]

# stolpec -> ID_VRSOMR
KODE = [
    ("plin", 1),
    ("daljinsko", 2),
    ("sanitarna_voda", 3),
    ("elektrika", 4),
    ("kanal", 5),
    ("vodov", 6),
    ("ind_vod", 7),
    ("komp_zrak", 8),
    ("UNP", 9),
    ("javna_r", 10),
]
# ---------------------------------------------------------------------------


def main():
    # 1) Varnostna kopija originala (nikoli ne prepiše obstoječe)
    if BACKUP_TABLE:
        if arcpy.Exists(BACKUP_TABLE):
            print("Varnostna kopija že obstaja, preskakujem:", BACKUP_TABLE)
        else:
            arcpy.management.Copy(IN_TABLE, BACKUP_TABLE)
            print("Varnostna kopija:", BACKUP_TABLE)

    # 2) Preveri polja
    src = {f.name.upper(): f for f in arcpy.ListFields(IN_TABLE)}
    missing = [c for c in KEY_FIELDS + [c for c, _ in KODE] if c.upper() not in src]
    if missing:
        raise ValueError("V {} manjkajo stolpci: {}".format(IN_TABLE, ", ".join(missing)))

    # 3) Nova izhodna tabela (nikoli ne prepiše obstoječe)
    if arcpy.Exists(OUT_TABLE):
        raise RuntimeError("Tabela {} že obstaja. Izberi drugo ime OUT_TABLE "
                           "ali jo najprej sam odstrani.".format(OUT_TABLE))
    out_ws, out_name = OUT_TABLE.rsplit("\\", 1)
    arcpy.management.CreateTable(out_ws, out_name)

    type_map = {"String": "TEXT", "Integer": "LONG", "SmallInteger": "SHORT",
                "Double": "DOUBLE", "Single": "FLOAT", "Date": "DATE",
                "BigInteger": "BIGINTEGER", "GUID": "GUID"}
    for k in KEY_FIELDS:
        sf = src[k.upper()]
        arcpy.management.AddField(OUT_TABLE, sf.name, type_map.get(sf.type, "TEXT"),
                                  field_length=sf.length if sf.type == "String" else None,
                                  field_alias=sf.aliasName)
    arcpy.management.AddField(OUT_TABLE, "VRSTA", "TEXT", field_length=50)
    arcpy.management.AddField(OUT_TABLE, "ID_VRSOMR", "LONG")

    # 4) Ena vrstica na vsako izpolnjeno vrsto omrežja
    key_cols = [src[k.upper()].name for k in KEY_FIELDS]
    vrsta_cols = [src[c.upper()].name for c, _ in KODE]
    nk = len(key_cols)

    counts = {k: 0 for _, k in KODE}
    n_in = n_none = 0
    with arcpy.da.SearchCursor(IN_TABLE, key_cols + vrsta_cols,
                               sql_clause=(None, "ORDER BY {}".format(key_cols[0]))) as cur, \
            arcpy.da.InsertCursor(OUT_TABLE, key_cols + ["VRSTA", "ID_VRSOMR"]) as ins:
        for r in cur:
            n_in += 1
            key = list(r[:nk])
            found = False
            for (col, koda), val in zip(KODE, r[nk:]):
                if val is None or str(val).strip() == "":
                    continue
                ins.insertRow(key + [col, koda])
                counts[koda] += 1
                found = True
            if not found:
                n_none += 1

    print("Ustvarjeno:", OUT_TABLE)
    print("Vhodnih vrstic: {}, izhodnih: {}, koncesij brez vrste: {}".format(
        n_in, sum(counts.values()), n_none))
    for col, koda in KODE:
        print("  ID_VRSOMR {:>2} ({}): {}".format(koda, col, counts[koda]))


if __name__ == "__main__":
    main()