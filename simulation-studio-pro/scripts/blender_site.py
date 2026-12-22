"""Optional local Blender 5.3 export of the chosen synthetic plan."""
import sys, json, math, os, tempfile
from pathlib import Path
import bmesh
import bpy
from mathutils import Vector, Matrix

sys.dont_write_bytecode=True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_plan import calculate, digest
from comparison import local_path

args = sys.argv[sys.argv.index("--")+1:]
if len(args)!=3 or args[-1]!="--yerel-izin":
    raise ValueError("sonuc.json yeni.blend --yerel-izin")
src,dst=map(local_path,args[:2])
if src.suffix.lower()!=".json" or src.stat().st_size>2**20 or dst.suffix.lower()!=".blend" or os.path.lexists(dst):
    raise ValueError("Yerel kayıt ve yeni bir .blend hedefi seçin.")
d=json.loads(src.read_bytes())
signature=d.pop("deney")
if (d["sema"]!="p3-1" or d["saha_onayi"] is not False or digest(d)!=signature
        or d["karar"]!=calculate(d["girdi"])):
    raise ValueError("Yeniden doğrulanmış sentetik sonuç gerekli.")
plan=d["karar"]["en_iyi"]
if not plan:
    raise ValueError("Uygun plan bulunamadı.")
years=d["karar"]["planlar"][plan]["yillar"]
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
s.name="Sentetik bakım sahası | "+plan
s["deney"],s["plan"],s["saha_onayi"]=signature,plan,False
s["aciklama"]="Temsili yerleşim. Uygulama projesi değildir."
s.unit_settings.system="METRIC"
s.frame_start,s.frame_end,s.render.fps=1,240,24
s.render.resolution_x,s.render.resolution_y=1920,1080
s.render.resolution_percentage=100
s.world=bpy.data.worlds.new("Gökyüzü")
s.world.color=(.35,.43,.52)
for i,row in enumerate(years):
    s.timeline_markers.new(f'{row["yil"]} | Kademe {row["kademe"]}',frame=1+48*i)


def material(name,rgb):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*rgb,1)
    return m


blue=material("Lacivert",(.025,.105,.2))
aqua=material("İlave hat",(.015,.48,.45))
gold=material("Sinyal sarısı",(1,.56,.045))
glass=material("Cam",(.05,.19,.24))
dark=material("Grafit",(.048,.062,.075))
steel=material("Çelik",(.35,.43,.48))
ivory=material("Çatı",(.8,.84,.82))
sand=material("Beton",(.49,.53,.53))
rust=material("Turuncu",(.57,.13,.036))
meshes={}


def obj(name,data,pos,parent=None):
    o=bpy.data.objects.new(name,data)
    s.collection.objects.link(o)
    o.parent=parent
    o.location=pos
    return o


def part(parent,name,pos,size,mat,wheel=False):
    key=(size,mat.name,wheel)
    if key not in meshes:
        mesh=bpy.data.meshes.new(name)
        bm=bmesh.new()
        if wheel:
            bmesh.ops.create_cone(bm,cap_ends=True,segments=24,radius1=.5,radius2=.5,depth=size[1])
            bmesh.ops.rotate(bm,verts=list(bm.verts),matrix=Matrix.Rotation(math.pi/2,3,"X"))
        else:
            bmesh.ops.create_cube(bm,size=1)
            bmesh.ops.scale(bm,vec=size,verts=list(bm.verts))
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(mat)
        meshes[key]=mesh
    return obj(name,meshes[key],pos,parent)


def locomotive(track,paint,x):
    body=obj("Lokomotif",None,(x,0,.3),track)
    def box(name,pos,size,mat):
        return part(body,name,pos,size,mat)
    box("Şasi",(0,0,1.15),(17,3,.4),dark)
    box("Makine dairesi",(0,0,2.49),(11,2.88,2.28),paint)
    box("Radyatör",(0,0,3.72),(6,2.3,.2),steel)
    for side in (-1,1):
        box("Kabin",(side*7,0,2.65),(3,2.88,2.6),paint)
        box("Kabin çatısı",(7*side,0,4.075),(3,3,.25),ivory)
        box("Ön cam",(8.48*side,0,3.24),(.04,2.55,.95),glass)
        box("Şerit",(0,side*1.46,2.04),(17,.04,.23),gold)
        box("Boji",(side*5,0,.72),(4,1.14,.54),steel)
        for sign in (-1,1):
            box("Yan cam",(7*sign,side*1.46,3.24),(2.4,.04,.95),glass)
            box("Far",(8.48*sign,side*.92,1.89),(.04,.38,.29),gold)
            for dx in (-1.5,0,1.5):
                part(body,"Tekerlek",(5*sign+dx,side*.78,.5),(1,.24,1),dark,True)


part(None,"Saha 96 × 56 m",(0,0,-.2),(96,56,.4),sand)
for i,y in enumerate((20,12,4,-4,-12,-20)):
    track=obj(f"H{i+1}",None,(0,y,0))
    paint=blue if i<4 else aqua
    for x in range(-40,41):
        part(track,"Travers",(x,0,.075),(.23,2.65,.15),dark)
    for side in (-1,1):
        part(track,"Ray",(0,side*.78,.225),(82,.1,.15),steel)
        part(track,"Duvar",(-29,side*3.22,3),(24,.22,6),ivory)
        for x in (-40.8,-33,-25,-17.2):
            part(track,"Kolon",(x,side*3.38,3.2),(.2,.2,6.4),steel)
    part(track,"Hangar",(-29,0,6.2),(24,7.25,.45),ivory)
    part(track,"Alınlık",(-17,0,5.62),(.24,7,.92),paint)
    for x in (-36,-25):
        part(track,"Işıklık",(x,0,6.54),(6,2.1,.17),glass)
    locomotive(track,rust if i==2 else paint,(5,0,9,-3,5,5)[i])
    if i>=4:
        for k,row in enumerate(years):
            track.scale=(float(row["kademe"]>=i-3),)*3
            for f in (1+48*k,48+48*k):
                track.keyframe_insert(data_path="scale",frame=f)
for y in (-26,26):
    for x in range(-40,41,20):
        part(None,"Direk",(x,y,4),(.16,.16,8),steel)
        part(None,"Armatür",(x,y,8),(1.4,.55,.22),gold)

sun=obj("Güneş",bpy.data.lights.new("Güneş","SUN"),(0,0,40))
sun.data.energy=3
sun.data.angle=.12
sun.rotation_euler=(.52,-.42,-.3)
cam=obj("Kamera",bpy.data.cameras.new("Genel görünüm"),(0,0,0))
s.camera=cam
cam.data.type="ORTHO"
cam.data.ortho_scale=132
cam.data.clip_end=500
for f,x in ((1,22),(120,44),(240,66)):
    cam.location=(x,-95,74)
    cam.rotation_euler=(Vector((0,0,2))-cam.location).to_track_quat("-Z","Y").to_euler()
    cam.keyframe_insert(data_path="location",frame=f)
    cam.keyframe_insert(data_path="rotation_euler",frame=f)
for screen in bpy.data.screens:
    for a in screen.areas:
        if a.type=="VIEW_3D":
            a.spaces.active.region_3d.view_perspective="CAMERA"
            a.spaces.active.shading.color_type="MATERIAL"
            a.spaces.active.overlay.show_overlays=False
s.frame_set(1)
with tempfile.TemporaryDirectory(dir=dst.absolute().parent) as tmp:
    f=Path(tmp)/"saha.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(f),compress=True,copy=True)
    os.link(f,dst)
print("SAVED",signature,len(s.objects))
