import bpy, sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from comparison import local_path
args=sys.argv[sys.argv.index('--')+1:]
if len(args)!=3 or args[-1]!='--yerel-izin':
    raise ValueError('kare klasörü, yeni.mp4 ve --yerel-izin gerekli')
p,out=[local_path(x).absolute() for x in args[:2]]
if out.suffix.lower()!='.mp4' or out.exists() or not p.is_dir():
    raise ValueError('Yeni .mp4 adı ve yerel kare klasörü gerekli.')
frames=sorted(p.glob("*.jpg"))
assert len(frames)==240 and all(not f.is_symlink() and f.is_file() for f in frames)
assert [x.name for x in frames]==['f%04d.jpg'%i for i in range(240)]
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
ed=s.sequence_editor_create()
strip=ed.strips.new_image("Simülasyon",str(frames[0]),1,1)
for f in frames[1:]: strip.elements.append(f.name)
strip.frame_final_duration=len(frames)
s.frame_start,s.frame_end=1,len(frames)
r=s.render
r.resolution_x,r.resolution_y,r.resolution_percentage=3840,2160,100
r.fps=24
r.image_settings.media_type="VIDEO"
r.image_settings.file_format="FFMPEG"
r.ffmpeg.format="MPEG4"
r.ffmpeg.codec="H264"
r.ffmpeg.constant_rate_factor="HIGH"
r.ffmpeg.ffmpeg_preset="REALTIME"
s.view_settings.view_transform="Standard"
r.filepath=str(out)
r.threads_mode='FIXED'
r.threads=6
print("START",len(strip.elements),strip.frame_final_duration)
bpy.ops.render.render(animation=True)
print("END",out.stat().st_size)
