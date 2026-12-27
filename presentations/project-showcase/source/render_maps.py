import geopandas as gpd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import sys
D=sys.argv[1] if len(sys.argv)>1 else "codab/"  # folder with unzipped COD-AB v03 GeoJSON (bgd_admin_boundaries.geojson.zip)
a0=gpd.read_file(D+"bgd_admin0.geojson"); a1=gpd.read_file(D+"bgd_admin1.geojson")
a2=gpd.read_file(D+"bgd_admin2.geojson"); a3=gpd.read_file(D+"bgd_admin3.geojson")
print(len(a1),len(a2),len(a3)); print(list(a2.columns))
for g in (a0,a1,a2,a3): g["geometry"]=g.geometry.simplify(0.002)
OUT="assets/rendered/"
NAVY="#14213D"; GOLD="#C9A227"; GREEN="#1F4D3A"; TEAL="#2A9D8F"
# 1 title map
fig,ax=plt.subplots(figsize=(6,7.5),dpi=220); fig.patch.set_facecolor(NAVY); ax.set_facecolor(NAVY)
a3.plot(ax=ax,facecolor="#1B3550",edgecolor="#2E5470",linewidth=0.15)
a2.boundary.plot(ax=ax,color=TEAL,linewidth=0.35,alpha=0.9)
a1.boundary.plot(ax=ax,color=GOLD,linewidth=0.9)
ax.set_axis_off(); ax.set_aspect(1/0.92); plt.savefig(OUT+"title_map.png",facecolor=NAVY,bbox_inches="tight",pad_inches=0.05); plt.close()
# 2 hierarchy
fig,axs=plt.subplots(1,3,figsize=(12,5.2),dpi=200); fig.patch.set_facecolor("white")
cols=["#1F4D3A","#2F6B52","#4C8B6E","#7FB08F","#A9C9A4","#C9A227","#2A9D8F","#5D7A99"]
a1=a1.reset_index(drop=True)
for i,(g,t,n) in enumerate([(a1,"Divisions (ADM1)",8),(a2,"Districts (ADM2)",64),(a3,"Upazilas (ADM3)",507)]):
    ax=axs[i]
    if i==0: a1.plot(ax=ax,color=[cols[k%8] for k in range(len(a1))],edgecolor="white",linewidth=0.8)
    else:
        g.plot(ax=ax,facecolor="#E3EEE7",edgecolor=GREEN,linewidth=0.5 if i==1 else 0.15)
        a1.boundary.plot(ax=ax,color=NAVY,linewidth=0.7)
    ax.set_axis_off(); ax.set_aspect(1/0.92)
plt.subplots_adjust(wspace=0.02,left=0.01,right=0.99,top=0.99,bottom=0.01)
plt.savefig(OUT+"admin_hierarchy.png",bbox_inches="tight",pad_inches=0.05); plt.close()
# 3 bandarban locator + 4 terrain cells
name_col=[c for c in a2.columns if c.lower() in("adm2_name","adm2_en")][0]
pc=[c for c in a2.columns if c.lower()=="adm2_pcode"][0]
band=a2[a2[pc]=="BD2003"]; print(band[name_col].tolist())
land=["N20_E092","N21_E089","N21_E090","N21_E091","N21_E092","N22_E088","N22_E089","N22_E090","N22_E091","N22_E092","N23_E088","N23_E089","N23_E090","N23_E091","N23_E092","N24_E088","N24_E089","N24_E090","N24_E091","N24_E092","N25_E088","N25_E089","N25_E090","N25_E091","N25_E092","N26_E088","N26_E089"]
for name,cells in (("coverage_locator.png",False),("terrain_cells.png",True)):
    fig,ax=plt.subplots(figsize=(5.2,6.4),dpi=220); fig.patch.set_facecolor("white")
    a2.plot(ax=ax,facecolor="#EEF2F0",edgecolor="#B7C4BD",linewidth=0.3)
    a1.boundary.plot(ax=ax,color="#7A8A82",linewidth=0.6)
    if cells:
        for c in land:
            la=int(c[1:3]); lo=int(c[5:8]); acq=c in("N21_E092","N22_E092")
            ax.add_patch(Rectangle((lo,la),1,1,facecolor=(GOLD if acq else TEAL),alpha=(0.55 if acq else 0.13),edgecolor=(GOLD if acq else TEAL),linewidth=1.2 if acq else 0.7))
        ax.set_xlim(87.8,93.2); ax.set_ylim(20.4,27.1)
    band.plot(ax=ax,facecolor=GOLD if not cells else "none",edgecolor=NAVY,linewidth=1.2)
    ax.set_axis_off(); ax.set_aspect(1/0.92)
    plt.savefig(OUT+name,bbox_inches="tight",pad_inches=0.05); plt.close()
