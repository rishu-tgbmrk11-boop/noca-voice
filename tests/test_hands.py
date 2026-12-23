"""Fake keyboard and windows: nothing touches the real screen."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hands as h
class R:
    def __init__(s,c,b):s.status_code,s.b=c,b
    def json(s):return s.b
    def raise_for_status(s):pass
sent=[];front=[111];owners={111:'calc.exe',222:'windowsterminal.exe',333:'chrome.exe'};refuse=[];onget=[None]
class Api:
    n=0
    def get(s,*a,**k):
        if onget[0]:front[0]=onget[0]
        s.n+=1;return R(200,{"data":{"state":{"header":{"state_id":"g"}}}})
    def post(s,u,json):
        mode=refuse.pop(0) if refuse else 'ok'
        if mode=='stale':return R(409,{"ok":False,"error":{"code":"state_stale"}})
        if mode=='focus':return R(200,{"ok":True,"data":{"results":[{"execution":{"status":"refused"},"error":{"code":"visual_focus_precondition_failed"}}],"final_successor_state_id":None}})
        sent.append((front[0],json["actions"][0]["action"]));return R(200,{"ok":True,"data":{"results":[{"execution":{"status":"dispatched"}}],"final_successor_state_id":"n"}})
class U:
    def __getattr__(s,k):return lambda *a:1
    def GetForegroundWindow(s):return front[0]
    def WindowFromPoint(s,p):return front[0]
    def GetAncestor(s,h,n):return h
h.api,h.u32,h.owner,h.clipboard,h.settled,h.grab=Api(),U(),lambda w:owners[w],lambda n=None:None,lambda *a:h.ImageGrab.Image.new('RGB',(1920,1080)),lambda:h.ImageGrab.Image.new('RGB',(1920,1080))
h.mmap=None;h.signals=bytearray(32+320*180*3);h.items_now=lambda:(1,None);h.time.sleep=lambda s:None
def cmd(f,run=1,stops=0,new=0,c=[0]):c[0]+=1;h.signals[:20]=struct.pack('5i',run,stops,new,c[0],f);h.state=None
bad=0
def t(name,f,ok,n):
    global bad
    sent.clear();g=h.api.n
    try:f();r='done'
    except ValueError as e:r=str(e)
    good=(r=='done')==ok and len(sent)==n;bad+=not good;print('ok ' if good else 'BAD',name,'|',r[:75],sent)
cmd(111);front[0]=111;t('normal typing',lambda:h.type_text('a'),True,1)
front[0]=222;t('user switched to terminal',lambda:h.type_text('a'),False,0)
front[0]=333;t('user switched to browser',lambda:h.type_text('a'),False,0)
h.look();t('after looking again it may type',lambda:h.type_text('a'),True,1)
front[0]=222;h.look();t('terminal is always blocked',lambda:h.press_keys(['enter']),False,0)
cmd(111);front[0]=111;refuse[:]=['stale'];t('old state is retried once',lambda:h.press_keys(['a']),True,1)
cmd(111);h.state='x';refuse[:]=['focus'];onget[0]=222;t('today: refused, then terminal came forward',lambda:h.type_text('64*37='),False,0);onget[0]=None
cmd(111);front[0]=222;t('switched before the first step',lambda:h.type_text('a'),False,0)
cmd(111);front[0]=333;t('click after a switch',lambda:h.click(5,5),False,0);t('drag after a switch',lambda:h.drag(5,5,9,9),False,0)
front[0]=111;t('normal click',lambda:h.click(5,5),True,1)
cmd(111,run=0);front[0]=111;t('stopped: nothing moves',lambda:h.do_steps([{"do":"keys","keys":["a"]}]*5),False,0)
cmd(111);t('30 steps with drags',lambda:h.do_steps([{"do":"drag","x1":1,"y1":2,"x2":3,"y2":4}]*30),True,30)
t('61 steps refused whole',lambda:h.do_steps([{"do":"keys","keys":["a"]}]*61),False,0)
cmd(111);t('other names for steps',lambda:h.do_steps([{"do":"triple_click","x":1,"y":2},{"do":"press_keys","keys":"ctrl+a"},{"do":"key","key":"enter"},{"do":"left_click_drag","x":1,"y":2,"x2":3,"y2":4}]),True,4)
cmd(111);t('a mistake in step 3 stops all of them',lambda:h.do_steps([{"do":"click","x":1,"y":2}]*2+[{"do":"press_placeholder"}]),False,0)
cmd(111);t('a click without a place',lambda:h.do_steps([{"do":"click","x":1}]),False,0)
cmd(111);o=h.step
def st(*a,**k):o(*a,**k);len(sent)==2 and h.signals.__setitem__(slice(0,20),struct.pack('5i',1,1,0,struct.unpack('5i',h.signals)[3],111))
h.step=st;t('stop said during steps',lambda:h.do_steps([{"do":"keys","keys":["a"]}]*9),False,2)
def st(*a,**k):o(*a,**k);len(sent)==3 and h.signals.__setitem__(slice(0,20),struct.pack('5i',1,1,1,struct.unpack('5i',h.signals)[3],111))
h.step=st;cmd(111,stops=1);t('new words pause the steps',lambda:h.do_steps([{"do":"keys","keys":["a"]}]*9),False,3)
h.step=o;opened=[];h.os.startfile=opened.append
F=[r'C:\p\basketball-club',r'C:\p\noca-voice',r'C:\p\photos']
def same(name,got,want):
    global bad
    bad+=got!=want;print('ok ' if got==want else 'BAD',name,'|',got)
def found(n,among):
    try:return h.find_folder(n,among)
    except ValueError:return None
same('spoken folder name',found('Basket Ball Club',F),F[0]);same('unknown folder',found('taxes',F),None)
same('two equal folders',found('app',[r'C:\a\app',r'C:\b\app']),None)
h.folders=lambda:F;cmd(111);h.open_claude_code('basketball club','submit one alpha & stop?')
same('Claude link',opened,['claude://code/new?q=submit%20one%20alpha%20%26%20stop%3F&folder=C%3A%5Cp%5Cbasketball-club'])
opened.clear();cmd(111,run=0);t('stopped: Claude is not opened',lambda:h.open_claude_code('noca voice','x'),False,0)
cmd(111);t('the Claude app itself stays blocked',lambda:h.open_app('Claude'),False,0);same('nothing else opened',opened,[])
owners[444]='claude.exe';front[0]=444;cmd(444);t('clicking in Claude stays blocked',lambda:h.click(5,5),False,0);t('typing in Claude stays blocked',lambda:h.type_text('a'),False,0)
h.loading.join=lambda *a:None;h.apps.clear();h.apps.update({'paint':'x','unity player':'y'});h.gone.clear();h.gone.update({'unity hub','unity','pycharm 2026.2.3','paint'})
same('removed apps',[h.removed(n) for n in('Unity Hub','unity hub beta','PyCharm','Paint','Unity','Notepad')],['unity hub','unity hub','pycharm 2026.2.3',None,'unity',None])
cmd(111);t('an app that was removed is not opened',lambda:h.open_app('Unity Hub'),False,0);same('nothing was opened',opened,[])
import threading,time;closed=threading.Event();h.os.startfile=lambda w:closed.wait(5);b=time.time()
t('a message of Windows does not hold it up',lambda:h.skills.launch('x',0.3),False,0);same('and that at once',time.time()-b<1,True);closed.set();h.os.startfile=opened.append
front[0]=111;screen=[h.ImageGrab.Image.new('RGB',(1920,1080),'white')];h.settled=lambda *a:screen[0];h.grab=lambda:screen[0]
def message(n,c=[50]):c[0]+=1;h.signals[20:28]=struct.pack('2i',c[0],n)
def kind(x):return 'picture' if not isinstance(x,str) else 'same' if 'same' in x else 'later'
cmd(111);message(3);h.shown[0]=None
same('three clicks, one picture',[kind(h.click(5,5)) for _ in range(3)],['later','later','picture'])
message(1);same('nothing changed',kind(h.click(5,5)),'same')
d=screen[0]=screen[0].copy();d.paste('black',(300,300,318,318));message(1);same('a small tick box is a change',kind(h.click(5,5)),'picture')
cmd(111);message(1);same('new command: never compared with an older picture',kind(h.click(5,5)),'picture')
message(0);d=screen[0]=d.copy();d.paste('red',(0,0,99,99));same('count unknown: send a picture',kind(h.click(5,5)),'picture')
# answers in words instead of pictures
from PIL import Image as I, ImageDraw as D
B=('Button','Save','',(100,100,300,160));M=[('Menu item',n,'',(100,170+i*50,400,215+i*50)) for i,n in enumerate(('Paid','Shipped','Returned'))]
T=lambda v:('Checkbox','Night light',v,(600,100,900,150))
def view(items,extra=lambda d:None):
    im=I.new('RGB',(1920,1080),'white');d=D.Draw(im)
    for k,n,v,r in items:d.rectangle(r,outline='black',width=3);d.text((r[0]+9,r[1]+9),n+v,fill='black',font_size=28)
    extra(d);return im
def after(before,items,extra=lambda d:None,first=lambda d:None):
    cmd(111);h.known.update(front=1,items=before,words=0);h.shown[:]=view(before,first).resize((1280,720)),h.signal()[3];h.sent[0]=h.shown[0];h.items_now=lambda:(1,items);message(1);h.turn[:]=[0,0];return h.picture(view(items,extra))
def said(x):return x if isinstance(x,str) else 'PICTURE'
a=said(after([B],[B]+M));same('a menu that opened is told in words',('+ Menu item "Shipped" 167,162' in a,'Save' in a),(True,False))
h.grab=lambda:view([B]+M);same('look still gives a real picture',said(h.look()),'PICTURE')
a=said(after([B,T('not ticked')],[B,T('ticked')]));same('a tick is told in words','+ Checkbox "Night light" = ticked' in a,True)
logo=lambda c:lambda d:d.ellipse((1100,500,1400,800),fill=c)
same('a drawing that changed colour needs a picture',said(after([B],[B],logo('green'),logo('purple'))),'PICTURE')
same('also when a menu opens at the same time',said(after([B],[B]+M,logo('green'),logo('purple'))),'PICTURE')
dot=lambda c:lambda d:d.ellipse((1500,100,1526,126),fill=c)
same('and a small status light',said(after([B,T('ticked')],[B,T('not ticked')],dot('red'),dot('lime'))),'PICTURE')
same('a whole new page is a picture',said(after([B],[('Text',f'line {i}','',(50,i*20,900,i*20+18)) for i in range(50)])),'PICTURE')
got=[]
for i in range(5):
    h.items_now=lambda:(1,[B,T(str(i))]);message(1);h.turn[:]=[0,0];got.append('words' if isinstance(h.picture(view([B,T(str(i))])),str) else 'picture')
same('never more than three in a row without a picture',got,['picture','words','words','words','picture'])
# whole paths by name
cmd(111);front[0]=111;h.window_items=lambda:[('Button','File','',10,10),('Menu item','Save as','',20,40)]
t('a path of names',lambda:h.click_on(['File','Save as']),True,2)
cmd(111);t('it stops at the first missing name',lambda:h.click_on(['File','Export','Delete all']),False,1)
h.window_items=lambda:[('Button','Delete','',10,10),('Button','Delete','',50,10)]
cmd(111);t('two with one name: none is clicked',lambda:h.click_on(['Delete']),False,0)
print('FAILED' if bad else 'all pass',flush=True);os._exit(bad>0)
