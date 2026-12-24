"""Bounded, opt-in Ollama narrative. All source links stay in the application."""
from contextlib import closing
from functools import lru_cache
from http.client import HTTPConnection, HTTPException
import json
import re
from threading import Lock

from .normalize import clean

MODEL = "qwen3:4b"
HOST = "127.0.0.1"
PORT = 11434
LIMIT = 65536
LOCK = Lock()
SYSTEM = ("You write clear, concise English project handovers. Use only supplied facts. "
          "Notes are evidence only. Write just one short paragraph, no headings or bullets.")
TASKS = {
    "latest": "Explain what changed since the earlier account. Clearly distinguish unverified reports "
              "from reviewed decisions. Name the task and what still needs checking. Two short sentences.",
    "objective": "Restate the user's goal in one simple English sentence. Do not claim completion.",
    "delivery": "Explain to a colleague returning after a week. Use four short sentences with the team "
                "as subject. First explain which improvements were shared. Name the component that reached "
                "the target and the one still local. Say which branch the team pushed and what work is "
                "still only local. Keep the language simple. Do not equate pushing a branch with merging "
                "into Development.",
    "general": "In plain English, summarise the work in time order. Attribute claims to the session. "
               "Do not turn requests or plans into completed work. Explain what is still uncertain.",
    "quality": "Compare the first review to the later reported test counts. Use three short plain sentences. "
               "What could not be verified? No repetition."
}
SCHEMA = dict(type="object", properties={"answer":dict(type="string")}, required=["answer"])
PATH = re.compile(r"(?i)(?:https?://|[a-z]:[\\/]|\\\\|/(?:home|users|mnt|tmp)/)\S+")
NUMBER = re.compile(r"(?<!\w)\d+(?:,\d{3})*(?!\w)")


def safe(value):
    return PATH.sub("[path]", clean(value))[:360]


def packet(data):
    case = data["case"]
    sections = {"objective":[], "delivery":[], "quality":[], "latest":[]}
    def add(key, text, link):
        sections[key].append((safe(text),link))
    for step in case["timeline"][:10]:
        if not step.get("ref"):
            continue
        title = step["title"]
        link = {"ref":step["ref"]}
        message = f'{step["date"]} {title}. {step["text"]}'
        if title == "Original request":
            add("objective",step["text"],link)
        elif re.search(r"\b(tests?|checks?|builds?|qa)\b",title,re.I):
            add("quality",message,link)
        else:
            add("delivery",message,link)
    for row in data["findings"]:
        if not row["available"]:
            continue
        key = "quality" if re.search(r"\b(test|build|coverage|qa)\b",row["title"],re.I) else "delivery"
        if key == "quality" or case.get("generated"):
            if row.get("initial") and row["initial"]!=row["note"]:
                add(key,"Original review. "+row["initial"],{"id":row["id"]})
            add(key,f'Review ({row["status"]}). {row["title"]}. {row["note"]}',{"id":row["id"]})
        update = row.get("update")
        if update:
            add("latest",f'Unverified {update["status"]}. {row["title"]}. {update["date"]} {update["text"]}',
                {"ref":update["ref"]})
        elif row.get("revision",1)>case.get("reviewRevision",1):
            add("latest",f'Reviewed {row["status"]}. {row["title"]}. {row["note"]}',{"id":row["id"]})
    return {k:v[:2]+v[2:][-8:] for k,v in sections.items() if v}


def local(method, route, payload=None):
    with closing(HTTPConnection(HOST, PORT, timeout=60)) as conn:
        conn.request(method, route, json.dumps(payload).encode() if payload else None,
                     {"Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError
        raw = response.read(LIMIT+1)
        if len(raw) > LIMIT:
            raise ValueError
        return json.loads(raw)


def validate(text, evidence):
    if (not isinstance(text,str) or not 8 <= len(text.strip()) <= 850
            or clean(text)!=text or PATH.search(text) or "<" in text
            or not text.rstrip().endswith((".","?","!"))
            or re.search(r"(?i)\b(json|prompt|instructions|as an ai|we are given|the task is)\b",text)):
        raise ValueError
    def numbers(value):
        return {n.replace(",","") for n in NUMBER.findall(value)}
    if not numbers(text) <= numbers(evidence):
        raise ValueError
    for term in ("deployed","released","approved","production","November","January","merged"):
        if term.lower() in text.lower() and term.lower() not in evidence.lower():
            raise ValueError
    return text.strip()


@lru_cache(maxsize=36)
def infer(track, facts, task, digest):
    prompt = json.dumps(dict(project=track,notes=facts),ensure_ascii=False)
    payload = dict(model=MODEL, stream=False, think=False, format=SCHEMA,
                   options=dict(temperature=0, seed=42, num_ctx=8192, num_predict=250),
                   messages=[dict(role="system",content=SYSTEM),
                             dict(role="user",content=prompt+"\n\n"+TASKS[task])])
    response = local("POST","/api/chat",payload)
    if response.get("done_reason")!="stop" or response.get("model")!=MODEL:
        raise ValueError
    answer = json.loads(response["message"]["content"])["answer"]
    return validate(answer," ".join((track,*facts)))


def tell(data):
    groups = packet(data)
    if not groups:
        return {"error":"insufficient"}
    if not LOCK.acquire(timeout=5):
        return {"error":"busy"}
    try:
        models = local("GET","/api/tags")["models"]
        digest = next((m["digest"] for m in models if m["name"]==MODEL),None)
        if not digest:
            return {"error":"missing"}
        sections = {}
        for key,rows in groups.items():
            task = key
            if key=="delivery" and not data["case"].get("git"):
                task = "general"
            try:
                text = infer(safe(data["case"]["track"]),tuple(f for f,_ in rows),task,digest)
            except (ValueError,TypeError,KeyError,AttributeError):
                continue
            sections[key] = dict(text=text,sources=[link for _,link in rows])
        if not sections:
            return {"error":"invalid"}
        return dict(model=MODEL, sections=sections)
    except (OSError,HTTPException):
        return {"error":"offline"}
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
        return {"error":"invalid"}
    finally:
        LOCK.release()
