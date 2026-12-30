"""Import readable named attacks from a locally supplied HTML/TXT guide.
No guide text is distributed with this importer.
"""
import html.parser,re,struct,unicodedata
from pathlib import Path
from commands import display_command

# Move-table mapping verified against the supplied port's character records.
STYLES=("PAUL PHOENIX","LAW (FOREST)","LEI WULONG","KING","YOSHIMITSU","NINA WILLIAMS",
"HWOARANG","LING XIAOYU","EDDY GORDO","JIN KAZAMA","JULIA CHANG","KUMA / PANDA",
"BRYAN FURY","HEIHACHI MISHIMA","OGRE","MOKUJIN / TETSUJIN","GUN JACK","ANNA WILLIAMS",
"KAZUYA MISHIMA","JACK-2","PROTOTYPE JACK","MICHELLE CHANG","WANG JINREI","LEE CHAOLAN",
"ARMOR KING","GANRYU","KUNIMITSU","ANGEL / DEVIL","JUN KAZAMA","BRUCE IRVIN","BAEK DOO SAN",
"ALEX / ROGER","", "", "", "TRUE OGRE (OGRE-2)")
SHORT=("PAUL","LAW","LEI","KING","YOSHIMITSU","NINA","HWOARANG","XIAOYU","EDDY","JIN","JULIA",
"KUMA / PANDA","BRYAN","HEIHACHI","OGRE","MOKUJIN","GUN JACK","ANNA","KAZUYA","JACK-2","P-JACK",
"MICHELLE","WANG","LEE","ARMOR KING","GANRYU","KUNIMITSU","DEVIL / ANGEL","JUN","BRUCE","BAEK",
"ALEX / ROGER","UNKNOWN STYLE","DR B","GON","TRUE OGRE")
N=36; PAGES=32; RECORD=512; STRING=40; ROWS=2
FILE_LBA=3598; FILE_SIZE=1607680
FILE_OFF=FILE_SIZE-N*PAGES*RECORD
RAW_SHA256="e5210f321f170e24adccc47ad8a6480a1176bcfd70285d21c6a6bd9a6c1700d4"
assert FILE_OFF%2048==0
class Pre(html.parser.HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.active=False;self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=="pre":self.active=True
        if tag=="br" and self.active:self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag=="pre":self.active=False
    def handle_data(self,data):
        if self.active:self.parts.append(data)
def read_guide(path):
    text=Path(path).read_text(encoding="utf-8-sig",errors="replace")
    if re.search(r"<(?:html|pre)[\s>]",text,re.I):
        p=Pre();p.feed(text);text="".join(p.parts)
    return text
def norm_name(x):
    x=unicodedata.normalize("NFKD",x).encode("ascii","ignore").decode().upper()
    x=re.sub(r"[^A-Z0-9 +,./'()-]"," ",x)
    return " ".join(x.split())
DIR=r"(?:d/f|d/b|u/f|u/b|D/F|D/B|U/F|U/B|[fbduFBDU]|N|FC|WS|SS|QCF|QCB|HCF|HCB|RN|BK)"
STEP=rf"(?:{DIR}(?:\+[1-4](?:\+[1-4])*)?|[1-4](?:\+[1-4])*)"
SINGLE=re.compile(rf"^(?:CH )?{STEP}(?:[,~>]{STEP})*,?$")
def fmt(command):
    command=command.strip()
    # Tag follow-up is optional; show the unambiguous original attack.
    command=re.sub(r"\s+\[~5\]$","",command)
    if not SINGLE.fullmatch(command) or not re.search("[1-4]",command):return None
    command=command.rstrip(",")
    # Case is significant: uppercase direction in guide means hold.
    command=re.sub(r"(?<![A-Za-z])(?:D/F|D/B|U/F|U/B|[FBDU])(?![A-Za-z])",lambda m:"H"+m[0].replace("/",""),command)
    command=command.replace("/","").upper().replace("~"," FAST ").replace(">"," > ")
    command=display_command(command)
    if len(command)>33:return None
    return command
def parse(guide):
    sections={};current=None;mode="";context=""
    lines=guide.splitlines()
    for i,line in enumerate(lines):
        line=line.expandtabs(8).rstrip()
        m=re.fullmatch(r"\s*\|\s*(.+?)\s*\|\s*",line)
        if m and m[1].upper() in STYLES:
            current=m[1].upper();sections.setdefault(current,[]);mode="";context="";continue
        if m and i and re.fullmatch(r"=+",lines[i-1].strip()):current=None;mode="";continue
        if current is None:continue
        if line.startswith("GRAPPLING TECHNIQUES"):mode="throw";context="front";continue
        if line.startswith("SPECIAL TECHNIQUES"):mode="special";context="";continue
        if line.startswith("SAMPLE COMBOS"):mode="";continue
        # Later stance sections are context-dependent. Only use normal stance
        # or explictly labeled foot-forward entries. Do not attach names to
        # indented follow-ups whose prefix is missing.
        if i+1<len(lines) and re.fullmatch(r"-{5,}",lines[i+1].strip()) and line.strip():
            if mode=="special":
                upper=line.upper()
                if "STANDARD" in upper or "BOTH RIGHT FOOT" in upper:context=""
                elif "LEFT FOOT FORWARD" in upper:context="LFF"
                elif "RIGHT FOOT FORWARD" in upper:context="RFF"
                else:context="skip"
            continue
        if mode=="special" and context=="skip":continue
        if mode=="throw":
            if line.startswith("(Front)"):context="front";row=line[7:].lstrip()
            elif line.startswith("(") or line and not line[0].isspace():context="skip";continue
            elif context=="front":row=line.lstrip()
            else:continue
        elif mode=="special" and line and not line[0].isspace():row=line
        else:continue
        cols=re.split(r"\s{2,}",row,maxsplit=1)
        if len(cols)!=2:continue
        cmd,name=cols
        command=fmt(cmd)
        if not command:continue
        if mode=="special" and context:command=context+" "+command
        # Remove commentary, throw escape notation and optional tag annotation.
        name=re.split(r"\s*\*|\s*\{|\s*\[",name,maxsplit=1)[0].strip()
        if not name or name.startswith("(") or "_" in name:continue
        name=norm_name(name)
        if not name or len(name)>34 or len(command)>33:continue
        if (name,command) not in sections[current]:sections[current].append((name,command))
    if len(sections)<25:raise ValueError("Expected the supplied full arcade move guide (HTML or TXT)")
    return sections

def encode_pages(rows_by_style):
    pages=bytearray(N*PAGES*RECORD);counts=[]
    def string(s):
        b=s.encode("ascii")
        assert len(b)<STRING
        return b+bytes(STRING-len(b))
    if len(rows_by_style)!=N:raise ValueError("Invalid roster data")
    for style,rows in enumerate(rows_by_style):
        if not 1<=len(rows)<=ROWS*PAGES:raise ValueError("Move list exceeds safe page limit")
        count=(len(rows)+ROWS-1)//ROWS;counts.append(count)
        for pg in range(count):
            b=string(f"{SHORT[style]} {pg+1}/{count}")
            for j in range(ROWS):
                k=pg*ROWS+j
                name,cmd=rows[k] if k<len(rows) else ("","")
                b+=string(name)+string(cmd)
            start=(style*PAGES+pg)*RECORD
            pages[start:start+len(b)]=b
    return bytes(pages),counts,rows_by_style

def build_pages(path,lists):
    sections=parse(read_guide(path));rows_by_style=[]
    for style,heading in enumerate(STYLES):
        rows=list(sections.get(heading,[]))
        if not rows and style<len(lists):
            rows=[("DISC COMMAND",display_command(x)) for g in lists[style] for x in g[:12]]
        if not rows:rows=[("NO MATCHING MOVES","GUIDE HAS NO LIST")]
        rows_by_style.append(rows)
    if sum(bool(sections.get(x)) for x in STYLES)<29:raise ValueError("Too few recognizable roster sections")
    return encode_pages(rows_by_style)

def decode_v4(pages):
    """Read the user's prior patch's four-entry records, then paginate anew."""
    if len(pages)!=N*PAGES*RECORD:raise ValueError("Invalid v0.4 page area")
    rows_by_style=[]
    def string(b):
        if len(b)!=STRING or b"\0" not in b:raise ValueError("Bad v0.4 string")
        t,pad=b.split(b"\0",1)
        if any(pad) or any(c<32 or c>90 for c in t):raise ValueError("Bad v0.4 glyph")
        return t.decode("ascii")
    for style in range(N):
        rows=[];count=None
        for pg in range(PAGES):
            off=(style*PAGES+pg)*RECORD;b=pages[off:off+RECORD]
            if not any(b):
                if count is None or pg<count:raise ValueError("Missing v0.4 page")
                continue
            title=string(b[:STRING])
            if count is None:
                m=re.fullmatch(re.escape(SHORT[style])+r" 1/([1-9][0-9]*)",title)
                if not m:raise ValueError("Unknown v0.4 page title")
                count=int(m[1])
            if pg>=count or title!=f"{SHORT[style]} {pg+1}/{count}":raise ValueError("Inconsistent v0.4 pages")
            for j in range(4):
                off=STRING*(1+j*2)
                name=string(b[off:off+STRING]);cmd=string(b[off+STRING:off+2*STRING])
                if not name and not cmd:continue
                if not name or not cmd or len(name)>34 or len(cmd)>33:raise ValueError("Invalid v0.4 entry")
                rows.append((name,cmd))
            if any(b[9*STRING:]):raise ValueError("Unexpected data in v0.4 page")
        if count!=(len(rows)+3)//4:raise ValueError("v0.4 row count mismatch")
        rows_by_style.append(rows)
    return rows_by_style

