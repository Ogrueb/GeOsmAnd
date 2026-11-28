#!/usr/bin/env python3
"""Synthetic USMIN (zipped shapefile + zipped file geodatabase) and MRDS CSV near Leadville, CO,
for testing prepare_mines.py without the real downloads. Writes into the current folder."""
import csv, os, zipfile
from osgeo import ogr, osr
osr.UseExceptions()
wgs=osr.SpatialReference(); wgs.ImportFromEPSG(4326); wgs.SetAxisMappingStrategy(0)
alb=osr.SpatialReference(); alb.ImportFromEPSG(5070)
tr=osr.CoordinateTransformation(wgs,alb)
drv=ogr.GetDriverByName("ESRI Shapefile")
os.makedirs("shp",exist_ok=True)
ds=drv.CreateDataSource("shp/USMIN_pts.shp"); L=ds.CreateLayer("USMIN_pts",alb,ogr.wkbPoint)
for n,w in [("Ftr_Type",40),("Ftr_Name",80),("Ftr_Azimut",0),("Topo_Name",40),("Topo_Date",0),("Topo_Scale",0),("Remarks",80)]:
    L.CreateField(ogr.FieldDefn(n, ogr.OFTString if w else (ogr.OFTReal if n=="Ftr_Azimut" else ogr.OFTInteger)))
P=[(-106.2900,39.2500,"Adit","Little Jonny",135.0,"Leadville North",1950,24000,""),
   (-106.2950,39.2510,"Mine Shaft","",None,"Leadville North",1950,24000,"caved"),
   (-106.2960,39.2520,"Air Shaft","",None,"Leadville North",1970,24000,""),
   (-106.3000,39.2550,"Prospect Pit","",None,"Leadville North",1950,24000,""),
   (-106.3010,39.2560,"Gravel Pit","",None,"Leadville North",1950,24000,""),
   (-106.3020,39.2570,"Mine Dump","",None,"Leadville North",1950,24000,""),
   (-106.3030,39.2580,"Ore Chute","",None,"Leadville North",1950,24000,""),
   (-104.0,32.0,"Adit","outside box",90.0,"x",1950,24000,"")]
for lon,lat,t,nm,az,tp,d,s,r in P:
    f=ogr.Feature(L.GetLayerDefn()); g=ogr.Geometry(ogr.wkbPoint); g.AddPoint(lon,lat); g.Transform(tr); f.SetGeometry(g)
    f.SetField("Ftr_Type",t); f.SetField("Ftr_Name",nm); f.SetField("Topo_Name",tp); f.SetField("Topo_Date",d); f.SetField("Topo_Scale",s); f.SetField("Remarks",r)
    if az is not None: f.SetField("Ftr_Azimut",az)
    L.CreateFeature(f)
ds=None
ds=drv.CreateDataSource("shp/USMIN_polys.shp"); L=ds.CreateLayer("USMIN_polys",alb,ogr.wkbPolygon)
for n in ["Ftr_Type","Ftr_Name","Topo_Name"]: L.CreateField(ogr.FieldDefn(n, ogr.OFTString))
for t,(x,y) in [("Tailings",(-106.31,39.26)),("Open Pit Mine",(-106.32,39.27))]:
    g=ogr.CreateGeometryFromWkt(f"POLYGON(({x} {y},{x+0.002} {y},{x+0.002} {y+0.002},{x} {y+0.002},{x} {y}))"); g.Transform(tr)
    f=ogr.Feature(L.GetLayerDefn()); f.SetGeometry(g); f.SetField("Ftr_Type",t); f.SetField("Topo_Name","Leadville North"); L.CreateFeature(f)
ds=None
with zipfile.ZipFile("USMIN_Topo_ver10_shp.zip","w") as z:
    for fn in os.listdir("shp"): z.write("shp/"+fn,"USMIN/"+fn)
cols="dep_id,url,mrds_id,mas_id,site_name,latitude,longitude,region,country,state,county,com_type,commod1,commod2,commod3,oper_type,dep_type,prod_size,dev_stat,ore,gangue,other_matl,orebody_fm,work_type,model,alteration,conc_proc,names,ore_ctrl,reporter,hrock_unit,hrock_type,arock_unit,arock_type,structure,tectonic,ref,yfp_ba,yr_fst_prd,ylp,yr_lst_prd,dy_ba,disc_yr,prod_yrs,score".split(",")
rows=[dict(dep_id="10012345",url="https://mrdata.usgs.gov/mrds/show-mrds.php?dep_id=10012345",site_name="Little Johnny Mine",latitude="39.25015",longitude="-106.29010",state="Colorado",commod1="Gold, Silver",commod2="Lead, Zinc",commod3="Silver",oper_type="Underground",dep_type="Polymetallic replacement",dev_stat="Past Producer",ore="Galena, Sphalerite, Native Gold",gangue="Quartz, Fluorite",hrock_type="Dolomite",hrock_unit="Leadville Limestone",score="B"),
      dict(dep_id="10099999",site_name="Señorita prospect",latitude="39.40",longitude="-106.10",commod1="Molybdenum",dev_stat="Occurrence",score="E"),
      dict(dep_id="10088888",site_name="Utah thing",latitude="32.0",longitude="-104.0",commod1="Copper",dev_stat="Producer",score="A"),
      dict(dep_id="10077777",site_name="Near prospect pit",latitude="39.2553",longitude="-106.3002",commod1="Silver",dev_stat="Prospect",score="D")]
with open("mrds.csv","w",newline="",encoding="cp1252") as f:
    w=csv.DictWriter(f,cols); w.writeheader(); [w.writerow(r) for r in rows]
zipfile.ZipFile("mrds-csv.zip","w").write("mrds.csv")
import subprocess
subprocess.run(["ogr2ogr", "-f", "OpenFileGDB", "USMIN.gdb", "shp/USMIN_pts.shp", "-nln", "TopoMine_Points"], check=True)
subprocess.run(["ogr2ogr", "-f", "OpenFileGDB", "-update", "USMIN.gdb", "shp/USMIN_polys.shp", "-nln", "TopoMine_Polygons"], check=True)
with zipfile.ZipFile("USMIN_gdb.zip", "w") as z:
    for r, _, fs in os.walk("USMIN.gdb"):
        for fn in fs:
            z.write(os.path.join(r, fn))
print("wrote USMIN_Topo_ver10_shp.zip, USMIN_gdb.zip, mrds-csv.zip")
