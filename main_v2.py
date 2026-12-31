import pygame as pg
from datetime import datetime
from math import sin
from array import array
from math import pi
pg.init()
try:
    freq, fmt, channels = pg.mixer.get_init() or (0,0,0)
    alarm = pg.mixer.Sound(buffer=array("h", (int(3500*sin(2*pi*650*i/freq)) for i in range(freq//5) for _ in range(channels)))) if fmt == -16 and freq else None
except Exception:
    alarm = None
W,H=1200,760
screen=pg.display.set_mode((W,H),pg.RESIZABLE)
pg.display.set_caption('HomeGuard AI | Security simulation')
canvas=pg.Surface((W,H)); clock=pg.time.Clock()
font=lambda n,b=False: pg.font.SysFont('segoeui',n,bold=b)
fonts={n:font(n) for n in (12,14,16,18,20,24,30)}; fonts[31]=font(30,True)
BG='#101923'; PANEL='#192733'; TEXT='#e7edf3'; MUTED='#9aafbf'; GREEN='#55d6a0'; ORANGE='#ffbe70'; RED='#ff7582'; BLUE='#76b9f5'
def rect(c,r,rad=0,width=0): pg.draw.rect(canvas,c,r,width,border_radius=rad)
def text(s,x,y,n=16,c=TEXT): canvas.blit(fonts[n].render(str(s),True,c),(x,y))
def line(c,a,b,w=1): pg.draw.line(canvas,c,a,b,w)
scenarios=[('Resident','resident'),('Visiteur inconnu','unknown'),('Passant','passer'),('Attente prolongee','wait'),('Deux personnes','double'),('Ouverture forcee','forced'),('Livraison','delivery'),('Coupure Internet','offline'),('Panne camera','camera')]
ZONE=pg.Rect(324,482,192,144)
ACTORS=('resident','unknown','passer','wait','double','delivery')
mode='Maison'; dwell=0.; access_time=0.; in_zone=False; count=0; light=False; event='idle'; t=0; door=0.; internet=True; camera=True; approved=False; history=[]; manual=False; pos=[420,680]; last=''; buttons=[]
def log(s):
 history.insert(0,(datetime.now().strftime('%H:%M:%S'),s)); del history[6:]
def start(key):
 global event,t,approved,manual,internet,camera,pos,dwell,access_time,in_zone,count
 if key=='offline':
  internet=not internet;log('Internet '+('ON' if internet else 'OFF'));return
 if key=='camera':
  camera=not camera;approved=False;access_time=0;log('Camera '+('ON' if camera else 'OFF'));return
 event=key;t=0;approved=False;manual=False;pos=[420,680];dwell=0;access_time=0;in_zone=False;count=0
 log(dict((v,k) for k,v in scenarios).get(key,key))
def reset():
 global event,t,door,internet,camera,approved,manual,pos,last,dwell,access_time,in_zone,count,mode
 event='idle';t=0;door=0;internet=True;camera=True;approved=False;manual=False;pos=[420,680];last='';dwell=0;access_time=0;in_zone=False;count=0;mode='Maison';history.clear();log('Systeme initialise')
 if alarm:alarm.stop()
def status():
 if event=='forced': return 'ALERTE : ouverture non autorisee',RED
 if not camera: return 'Camera indisponible - acces bloque',ORANGE
 if approved: return 'Acces confirme - porte ouverte',GREEN
 if not in_zone: return ('Passant hors zone' if event=='passer' else 'Surveillance active'),GREEN
 if count>1: return 'Passage multiple : verifier',ORANGE
 if event=='resident': return 'Resident reconnu - confirmer',GREEN
 if event=='delivery': return 'Livraison - porte fermee',BLUE
 if dwell >= {'Maison':10,'Absence':5,'Nuit':3}[mode]: return 'Presence prolongee - notification',ORANGE
 return 'Visiteur : validation requise',ORANGE
def button(label,key,x,y,w,h=34,active=False):
 r=pg.Rect(x,y,w,h); rect('#30495b' if active else '#233744',r,7); rect('#52738b' if active else '#344b5b',r,7,1); text(label,x+10,y+7,14); buttons.append((r,key))
def person(x,y,label,color):
 pg.draw.ellipse(canvas,'#15232b',(x-15,y+12,30,12)); pg.draw.circle(canvas,color,(int(x),int(y-8)),9); rect(color,(x-12,y+2,24,22),8); rect(color,(x-20,y-22,40,50),3,1); text(label,x-20,y-42,12,color)
def room(x,y,w,h,name,fill):
 rect(fill,(x,y,w,h));rect('#b6b9b2',(x,y,w,h),0,4);text(name,x+12,y+10,14,'#dce6e7')
reset();running=True
while running:
 dt=min(clock.tick(60)/1000,.05);t+=dt
 for e in pg.event.get():
  if e.type==pg.QUIT:running=False
  if e.type==pg.KEYDOWN:
   if e.key==pg.K_ESCAPE:running=False
   if e.key==pg.K_r:reset()
  if e.type==pg.MOUSEBUTTONDOWN and e.button==1:
   sw,sh=screen.get_size(); mx,my=e.pos; p=(mx*W/sw,my*H/sh)
   for r,key in buttons:
    if r.collidepoint(p):
     if key.startswith('mode:'):mode=key[5:];log('Mode '+mode)
     elif key=='reset':reset()
     elif key=='approve' and event in ('resident','unknown','wait') and in_zone and count==1 and camera and not approved: approved=True;access_time=0;log('Autorisation manuelle')
     else:
      if key not in ('approve',):start(key)
 keys=pg.key.get_pressed()
 if event in ACTORS:
  if any(keys[k] for k in (pg.K_LEFT,pg.K_RIGHT,pg.K_UP,pg.K_DOWN)):
   manual=True
   pos[0]=max(60,min(770,pos[0]+(int(keys[pg.K_RIGHT])-int(keys[pg.K_LEFT]))*150*dt));pos[1]=max(445 if not approved else 160,min(680,pos[1]+(int(keys[pg.K_DOWN])-int(keys[pg.K_UP]))*150*dt))
  elif not manual:
   if event=='passer':pos=[80+(t*95)%680,661]
   elif approved:pos=[420,max(355,pos[1]-75*dt)]
   elif pos[1]>530:pos=[420,max(530,pos[1]-75*dt)]
 count=(int(ZONE.collidepoint(pos))+int(event=='double' and ZONE.collidepoint(pos[0]+48,pos[1]+36))) if camera and event in ACTORS else 0
 in_zone=count>0
 dwell=dwell+dt if in_zone else 0
 if approved:
  access_time+=dt
  if access_time>=5 or not camera:approved=False;event='idle';manual=False;in_zone=False;count=0;dwell=0
 target=1 if event=='forced' or approved else 0
 door+=max(-dt*2,min(dt*2,target-door));s,col=status()
 light=mode=='Nuit' and in_zone
 if s!=last:
  log(s);last=s
  if alarm:
   if event=='forced':alarm.play(-1)
   else:alarm.stop()
 canvas.fill(BG);text('HOMEGUARD',24,16,31);text('AI  /  SIMULATION LAB',238,27,16,BLUE);text('V2  |  DONNEES SIMULEES',930,26,14,MUTED)
 rect(PANEL,(20,66,800,650),14);rect(PANEL,(836,66,344,650),14)
 text('PLAN DE SURVEILLANCE',38,80,18);text('CAM 01  /  '+mode.upper(),620,84,14,MUTED)
 rect('#253e38' if mode!='Nuit' else '#192c35',(36,112,768,586),10)
 # road and paths
 rect('#414b52',(36,646,768,52));line('#a8a99a',(40,672),(800,672),2)
 rect('#777d74',(365,420,110,226));rect('#53665e',(72,130,660,300),5)
 room(80,138,240,155,'SALON','#52646e');room(320,138,220,155,'CHAMBRE','#565d71');room(540,138,184,284,'GARAGE','#4b5961');room(80,293,240,129,'CUISINE','#666d61');room(320,293,220,129,'ENTREE','#657077')
 rect('#82949b',(105,181,120,45),8);rect('#82949b',(105,222,45,42),8);rect('#354b55',(242,188,45,58),5)
 rect('#b0a9a0',(347,170,92,72),5);rect('#d1cbc1',(350,172,86,22),4);rect('#9ba7b1',(570,190,108,176),18);rect('#3e5462',(582,221,84,85),8)
 rect('#354b55',(105,331,180,25),5);rect('#b4a78e',(165,370,65,34),8)
 for x,y in [(64,470),(64,570),(760,474),(760,574),(260,555),(580,555)]:pg.draw.circle(canvas,'#37634e',(x,y),20);pg.draw.circle(canvas,'#508367',(x-5,y-5),11)
 zone=pg.Surface((220,210),pg.SRCALPHA);pg.draw.polygon(zone,(244,187,85,40),[(110,0),(0,210),(220,210)]);canvas.blit(zone,(310,426));pg.draw.lines(canvas,ORANGE,False,[(310,636),(420,426),(530,636)],1)
 rect(GREEN if in_zone else '#e0b86b',(324,482,192,144),7,2);text('ZONE DE CONTROLE',340,608,12,ORANGE)
 if light:
  glow=pg.Surface((110,180),pg.SRCALPHA);glow.fill((255,220,100,70));canvas.blit(glow,(365,450))
 text('ZONE : '+str(count)+' personne(s)  |  '+str(int(dwell))+' s',48,116,12,GREEN if in_zone else MUTED)
 rect('#19242b',(388,414,64,14));line('#c4a47c',(388,421),(388+64*(1-door),421-55*door),7)
 rect('#c3d2da' if camera else RED,(409,427,22,13),3);pg.draw.circle(canvas,'#273b4b',(420,433),4)
 if event in ACTORS:
  x,y=pos
  person(x,y,('RESIDENT SIM.' if event=='resident' else 'ID 01') if camera and in_zone else 'HORS DETECTION',GREEN if event=='resident' and camera and in_zone else ORANGE if event in ('unknown','double','wait') else BLUE)
  if event=='double':person(x+48,y+36,'ID 02',ORANGE)
  if event=='delivery' and in_zone:rect('#c8a478',(455,545,26,22),3)
 if event=='forced':rect(RED,(380,407,80,30),4,3)
 text('CONTROLE & EVENEMENTS',852,80,18)
 rect('#101b24',(852,158,312,92),9);text('ETAT DU SYSTEME',866,168,12,MUTED);text(s,866,190,14,col);text('Porte : '+('ouverte' if door>.9 else 'fermee' if door<.1 else 'en mouvement'),866,218,14)
 text('Internet : '+('ON' if internet else 'OFF')+'   |   Camera : '+('ON' if camera else 'OFF'),852,260,14,MUTED)
 text('SCENARIOS  /  seuil '+str({'Maison':10,'Absence':5,'Nuit':3}[mode])+' s',852,286,14,BLUE)
 buttons.clear() # rebuild all controls for next event
 for i,m in enumerate(('Maison','Absence','Nuit')):button(m,'mode:'+m,852+i*104,113,98,active=mode==m)
 for i,(label,key) in enumerate(scenarios):button(label,key,852+(i%2)*158,310+(i//2)*37,152,32,event==key or (key=='offline' and not internet) or (key=='camera' and not camera))
 button('Confirmer acces','approve',1010,458,152,32);button('Reinitialiser','reset',852,500,310,32)
 text('JOURNAL LOCAL',852,544,14,BLUE)
 for i,(stamp,msg) in enumerate(history[:5]):text(stamp,852,568+i*25,12,MUTED);text(msg[:36],918,568+i*25,12)
 text('Fleches : deplacer le personnage   |   R : reset   |   Echap : quitter',26,731,14,MUTED)
 text('IA / capteurs : simules',1000,731,14,ORANGE)
 screen.blit(pg.transform.smoothscale(canvas,screen.get_size()),(0,0));pg.display.flip()
pg.quit()
