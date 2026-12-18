import arcpy
from glob import glob
import os

# spremeni workspace
arcpy.env.workspace = r"D:\zoblak\projekti\Petrol\podatki_odseki\odseki.gdb"
arcpy.env.overwriteOutput = True

# Pot do working mapa na SHU za Petrol
petrol_mapa = r"C:\Users\zoblak\Documents\projects\Petrol"

## Pot do csvjev z domenami
csv_pot = os.path.join(petrol_mapa, "odseki_nerazbiti_sifranti")
csv_files = glob(csv_pot + "/*.csv") # Beremo samo csv-je

## Naredimo slovar s CSV-ji
# V njem je kljuc pot do posameznega csv-ja
# vrednost slovarja pa predstavljajo imena stolpcev
slovar_csv = {}
for csv in csv_files:
    fields = arcpy.ListFields(csv)
    slovar_csv[csv] = [f.name for f in fields]
print(slovar_csv)

## ---------- NAREDIMO FIELD MAPPING IN IZVOZIMO CSV-JE V TABELO -------------------------
# lokacija kamor shranimo tabele
outLocation = r"D:\zoblak\projekti\Petrol\podatki_odseki\odseki.gdb"

for kljuc, vrednost in slovar_csv.items():
    # Zapisemo za katero tabelo iteriramo in končno ime tabele
    inTable = kljuc
    outTable = os.path.splitext(os.path.basename(kljuc))[0].lower()
    # Naredimo FieldMappings objekt
    field_mappings = arcpy.FieldMappings()
    field_mappings.addTable(kljuc)
    # Dodamo opis, vecinoma je to naziv
    naziv_index = field_mappings.findFieldMapIndex(vrednost[1])
    naziv_map = field_mappings.getFieldMap(naziv_index)
    naziv_field = naziv_map.outputField
    naziv_field.type = "String"
    naziv_field.length = 254
    naziv_map.outputField = naziv_field
    field_mappings.replaceFieldMap(naziv_index, naziv_map)
    # Dodamo še ID
    id_index = field_mappings.findFieldMapIndex(vrednost[0])
    id_map = field_mappings.getFieldMap(id_index)
    id_field = id_map.outputField
    id_field.type = "SmallInteger"
    id_map.outputField = id_field
    field_mappings.replaceFieldMap(id_index, id_map)
    # iZVOZ
    arcpy.conversion.TableToTable(inTable, outLocation, outTable, field_mapping=field_mappings)
print("field mapping narejen")

## ------------------- IZ TABEL IZDELAMO DOMENE ---------------------------------
for tabela in arcpy.ListTables():
    domTable = tabela

    # Vzamemo samo dejanska podatkovna polja, brez sistemskih
    fields = [f for f in arcpy.ListFields(tabela) if f.type not in ("OID", "Geometry", "GlobalID")]

    idField = fields[0].name      # prvi stolpec = ID
    descField = fields[1].name    # drugi stolpec = description
    dWorkspace = arcpy.env.workspace
    domName = tabela
    domDesc = tabela

    try:
        arcpy.management.TableToDomain(domTable, idField, descField, dWorkspace, domName, domDesc)
        print(f"domena {domName} ustvarjena v gdb")
    except arcpy.ExecuteError:
        err = arcpy.GetMessages(2)
        if "ERROR 000980" in err or "ERROR 160039" in err:
            print(f"Preskoceno za domeno '{domName}': {err}")
            continue
        raise

print("domene ustvarjene iz tabel")

## ----------------------- DOMENE V GDB-JU ASSIGNAMO K PRAVIM STOLPEC -----------------
# Da vemo v kateri stolpec katera domena spada ustvarimo seznam
# Spremeni v primeru drugacnih domen
# Spremeni da stolpci pasejo k svoji domeni
stolpci_za_domene = {
    "ID_OPER": "operaterji",
    "ID_VIR": "vir",
    "ID_PODJETJA": "podjetja",
    "ID_STATUS": "status",
    "ID_NATZ": "nat_z",
    "ID_NATXY": "nat_xy",
    "ID_MATERIAL_IZO": "material_izo",
    "ID_VRSTA": "odsek_vrsta",
    "ID_NACIN": "odsek_nacin",
    "ID_SISTEM": "odsek_sistem",
    "ID_STATUS": "status",
    "VIEW_STATUS": "view_status",
    "VPISANO": "vpisano"
}

# Iteracija skozi vsak fc v gdb
# za vsak gdb vstavimo domeno v pravi stolpec
for fc in arcpy.ListFeatureClasses():
    for kljuc, vrednost in stolpci_za_domene.items():
        try:
            arcpy.management.AssignDomainToField(fc, kljuc, vrednost)
            print(f"dodeljena domena {vrednost} na {fc}.{kljuc}")
        except arcpy.ExecuteError:
            print(f"Napaka pri {fc}.{kljuc}: {arcpy.GetMessages(2)}")

print("koncano!")