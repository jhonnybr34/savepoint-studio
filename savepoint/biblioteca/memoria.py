"""Memória local e formato portátil de projeto do Save Point Studio."""

import io
import json
import os
from pathlib import Path
from savepoint import resources
import sqlite3
import tempfile
import unicodedata
import zipfile

from PIL import Image, ImageOps

ESTUDOS = -1
PESSOAL = 0
ESTADOS = ("Referência", "Em revisão", "Aprovado", "Recusado")
MAX_IMAGE = 32 * 1024**2
MAX_BUNDLE = 512 * 1024**2
# Um PNG vazio de 24 megapixels ocupa poucos KB. Sem este teto, um pacote pequeno travaria o computador.
MAX_IMPORT = 2_000_000_000
FIELDS = ("title", "category", "notes", "state")
LIMITS = (160, 90, 16000, 30)


def folder():
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Save Point Studio"


def search_key(s):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", s.casefold())
        if not unicodedata.combining(c)
    )


# Ordem das colunas na página do personagem e das linhas na folha exportada.
FACINGS = (
    "Frente", "Direita", "Costas", "Esquerda",
    "Frente direita", "Costas direita", "Costas esquerda", "Frente esquerda",
)


def field(s, n, optional=False):
    if not isinstance(s, str) or len(s) > n or (not optional and not s.strip()):
        raise ValueError(f"Campo inválido ou maior que {n} caracteres.")
    return s.strip()


def check(info):
    data = {f: field(info[f], size, f == "notes") for f, size in zip(FIELDS, LIMITS)}
    if data["state"] not in ESTADOS:
        raise ValueError("Situação desconhecida.")
    return data


def prepare(raw):
    """Normaliza uma cópia. O arquivo original nunca é alterado."""
    if not raw:
        return None, None, None, ""
    if len(raw) > MAX_IMAGE:
        raise ValueError("A imagem ultrapassa 32 MB.")
    with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as src:
        if src.width * src.height > 24_000_000 or getattr(src, "n_frames", 1) != 1:
            raise ValueError("Use imagem estática com até 24 megapixels.")
        pic = ImageOps.exif_transpose(src).convert("RGBA")
    pic.info.clear()
    output = io.BytesIO()
    pic.save(output, "PNG")
    if output.tell() > MAX_IMAGE:
        raise ValueError("A cópia em PNG ultrapassa 32 MB.")
    pic.thumbnail((420, 310), Image.Resampling.LANCZOS)
    preview = io.BytesIO()
    pic.save(preview, "PNG")
    tile = Image.new("RGB", pic.size, (112, 112, 112))
    tile.paste(pic, mask=pic.getchannel("A"))
    signature = tile.resize((10, 10), Image.Resampling.BOX).tobytes()
    pixels = [
        rgb[:3] for rgb in pic.resize((80, 80)).get_flattened_data() if rgb[3] > 100
    ]
    colors = []
    if pixels:
        line = Image.new("RGB", (len(pixels), 1))
        line.putdata(pixels)
        quant = line.quantize(6).convert("RGB")
        colors = [
            "#%02X%02X%02X" % rgb for _, rgb in sorted(quant.getcolors(), reverse=True)
        ]
    return output.getvalue(), preview.getvalue(), signature, " ".join(colors)


class Library:
    def __init__(self, root=None):
        self.root = Path(root) if root is not None else folder()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "memoria.sqlite3")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS projects(
              id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, style TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS cards(
              id INTEGER PRIMARY KEY AUTOINCREMENT, scope INTEGER NOT NULL, title TEXT,
              category TEXT, notes TEXT, state TEXT, png BLOB, thumb BLOB, signature BLOB, palette TEXT);
            CREATE INDEX IF NOT EXISTS by_scope ON cards(scope);
            CREATE TABLE IF NOT EXISTS purposes(card INTEGER PRIMARY KEY, purpose TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_purpose AFTER DELETE ON cards
              BEGIN DELETE FROM purposes WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS access(project INTEGER PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS requests(
              id TEXT PRIMARY KEY, project INTEGER NOT NULL, prompt TEXT NOT NULL, title TEXT NOT NULL, refs TEXT NOT NULL,
              created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS sequences(
              id INTEGER PRIMARY KEY AUTOINCREMENT, project INTEGER NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS motion_keys(project INTEGER,token TEXT,plan INTEGER UNIQUE,PRIMARY KEY(project,token));
            CREATE TABLE IF NOT EXISTS reservations(request TEXT PRIMARY KEY,owner TEXT,until_at TEXT);
            CREATE TABLE IF NOT EXISTS animation_results(plan INTEGER,signature TEXT,card INTEGER,PRIMARY KEY(plan,signature));
            CREATE TRIGGER IF NOT EXISTS clear_work AFTER DELETE ON sequences
                BEGIN DELETE FROM motion_keys WHERE plan=OLD.id;
                DELETE FROM animation_results WHERE plan=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS clear_reservation AFTER DELETE ON requests
                BEGIN DELETE FROM reservations WHERE request=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS clear_result AFTER DELETE ON cards
                BEGIN DELETE FROM animation_results WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS sequence_frames(
              plan INTEGER NOT NULL, phase INTEGER NOT NULL, request TEXT UNIQUE, card INTEGER,
              guide BLOB, PRIMARY KEY(plan,phase));
            CREATE TRIGGER IF NOT EXISTS expire_motion AFTER DELETE ON projects
              BEGIN DELETE FROM sequences WHERE project=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS expire_plan AFTER DELETE ON sequences
              BEGIN DELETE FROM requests WHERE id IN (SELECT request FROM sequence_frames WHERE plan=OLD.id);
              DELETE FROM sequence_frames WHERE plan=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS expire_guide AFTER DELETE ON requests
              BEGIN UPDATE sequence_frames SET guide=NULL,request=NULL WHERE request=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS expire_frame AFTER DELETE ON cards
              BEGIN UPDATE sequence_frames SET card=NULL WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS request_images(request TEXT,card INTEGER,PRIMARY KEY(request,card));
            CREATE TABLE IF NOT EXISTS request_sheets(request TEXT PRIMARY KEY,card INTEGER,frames INTEGER,ms INTEGER);
            CREATE TABLE IF NOT EXISTS request_letters(request TEXT PRIMARY KEY,app TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS expire_letters AFTER DELETE ON requests
              BEGIN DELETE FROM request_letters WHERE request=OLD.id; END;
            CREATE TABLE IF NOT EXISTS origin_letters(card INTEGER PRIMARY KEY,app TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_letters AFTER DELETE ON cards
              BEGIN DELETE FROM origin_letters WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS origins(
              card INTEGER PRIMARY KEY,title TEXT,prompt TEXT,refs TEXT,sheet TEXT);
            CREATE TRIGGER IF NOT EXISTS drop_origin AFTER DELETE ON cards
              BEGIN DELETE FROM origins WHERE card=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS expire_sheets AFTER DELETE ON requests
              BEGIN DELETE FROM request_sheets WHERE request=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS expire_images AFTER DELETE ON requests
              BEGIN DELETE FROM request_images WHERE request=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS drop_grants AFTER DELETE ON projects
              BEGIN DELETE FROM access WHERE project=OLD.id;
              DELETE FROM requests WHERE project=OLD.id; END;
            CREATE TABLE IF NOT EXISTS clip_vectors(card INTEGER PRIMARY KEY,vector BLOB NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_vector AFTER DELETE ON cards
              BEGIN DELETE FROM clip_vectors WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS reference_sets(
              project INTEGER NOT NULL, name TEXT COLLATE NOCASE NOT NULL,
              rules TEXT NOT NULL, first INTEGER, second INTEGER, third INTEGER,
              PRIMARY KEY(project,name));
            CREATE TRIGGER IF NOT EXISTS forget_set AFTER DELETE ON projects
              BEGIN DELETE FROM reference_sets WHERE project=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS forget_card AFTER DELETE ON cards
              BEGIN
                UPDATE reference_sets SET first=NULLIF(first,OLD.id),
                  second=NULLIF(second,OLD.id), third=NULLIF(third,OLD.id) WHERE project=OLD.scope;
                DELETE FROM reference_sets WHERE project=OLD.scope
                  AND first IS NULL AND second IS NULL AND third IS NULL;
              END;
            CREATE TABLE IF NOT EXISTS pieces(
              card INTEGER PRIMARY KEY, packed BLOB NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_piece AFTER DELETE ON cards
              BEGIN DELETE FROM pieces WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS members(
              card INTEGER PRIMARY KEY,name TEXT NOT NULL,action TEXT NOT NULL,facing TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_member AFTER DELETE ON cards
              BEGIN DELETE FROM members WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS request_members(
              request TEXT PRIMARY KEY,name TEXT NOT NULL,action TEXT NOT NULL,facing TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS expire_member AFTER DELETE ON requests
              BEGIN DELETE FROM request_members WHERE request=OLD.id; END;
            CREATE TABLE IF NOT EXISTS versions(card INTEGER PRIMARY KEY,look TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_version AFTER DELETE ON members
              BEGIN DELETE FROM versions WHERE card=OLD.card; END;
            CREATE TABLE IF NOT EXISTS request_versions(request TEXT PRIMARY KEY,look TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS expire_version AFTER DELETE ON requests
              BEGIN DELETE FROM request_versions WHERE request=OLD.id; END;
            CREATE TABLE IF NOT EXISTS looks(
              project INTEGER NOT NULL,name TEXT NOT NULL,look TEXT NOT NULL,change TEXT NOT NULL,
              PRIMARY KEY(project,name,look));
            CREATE TRIGGER IF NOT EXISTS drop_looks AFTER DELETE ON projects
              BEGIN DELETE FROM looks WHERE project=OLD.id; END;
            CREATE TABLE IF NOT EXISTS hits(card INTEGER PRIMARY KEY,frames TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_hits AFTER DELETE ON cards
              BEGIN DELETE FROM hits WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS card_parts(card INTEGER PRIMARY KEY,parts TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_parts AFTER DELETE ON cards
              BEGIN DELETE FROM card_parts WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS kits(project INTEGER PRIMARY KEY,payload TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_kit AFTER DELETE ON projects
              BEGIN DELETE FROM kits WHERE project=OLD.id; END;
            CREATE TABLE IF NOT EXISTS kit_pieces(card INTEGER PRIMARY KEY,piece TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_kit_piece AFTER DELETE ON cards
              BEGIN DELETE FROM kit_pieces WHERE card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS request_kits(request TEXT PRIMARY KEY,piece TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS expire_kit AFTER DELETE ON requests
              BEGIN DELETE FROM request_kits WHERE request=OLD.id; END;
            CREATE TABLE IF NOT EXISTS clean_frames(
              request TEXT PRIMARY KEY,source INTEGER NOT NULL,slot INTEGER NOT NULL,card INTEGER,pose BLOB NOT NULL);
            CREATE TRIGGER IF NOT EXISTS keep_clean AFTER DELETE ON requests
              WHEN EXISTS(SELECT 1 FROM clean_frames WHERE request=OLD.id AND card IS NULL)
              BEGIN UPDATE clean_frames SET card=(SELECT MAX(id) FROM cards WHERE scope=OLD.project
                AND notes LIKE 'Pedido '||OLD.id||'%') WHERE request=OLD.id;
              DELETE FROM clean_frames WHERE request=OLD.id AND card IS NULL; END;
            CREATE TRIGGER IF NOT EXISTS drop_clean AFTER DELETE ON cards
              WHEN EXISTS(SELECT 1 FROM clean_frames WHERE source=OLD.id OR card=OLD.id)
              BEGIN DELETE FROM requests WHERE id IN (SELECT request FROM clean_frames WHERE source=OLD.id AND card IS NULL);
              DELETE FROM clean_frames WHERE source=OLD.id OR card=OLD.id; END;
            CREATE TABLE IF NOT EXISTS fixes(
              request TEXT PRIMARY KEY,source INTEGER NOT NULL,marks TEXT NOT NULL,
              board BLOB NOT NULL,guide BLOB NOT NULL,whole BLOB NOT NULL);
            CREATE TRIGGER IF NOT EXISTS expire_fix AFTER DELETE ON requests
              BEGIN DELETE FROM fixes WHERE request=OLD.id; END;
            CREATE TRIGGER IF NOT EXISTS drop_fix AFTER DELETE ON cards
              WHEN EXISTS(SELECT 1 FROM fixes WHERE source=OLD.id)
              BEGIN DELETE FROM requests WHERE id IN (SELECT request FROM fixes WHERE source=OLD.id); END;
            CREATE TABLE IF NOT EXISTS games(project INTEGER PRIMARY KEY,payload TEXT NOT NULL);
            CREATE TRIGGER IF NOT EXISTS drop_game AFTER DELETE ON projects
              BEGIN DELETE FROM games WHERE project=OLD.id; END;
        """)
        columns = {r[1] for r in self.db.execute("PRAGMA table_info(request_sheets)")}
        if "cols" not in columns:
            with self.db:
                self.db.execute("ALTER TABLE request_sheets ADD COLUMN cols INTEGER")
        # Cada estudo junta os tópicos de um assunto. A tela mostra o estudo; o pedido usa só os tópicos que servem.
        self.guides, self.topics = [], []
        for i, row in enumerate(json.loads(resources.STUDIES.read_text("utf8")), 1):
            same = dict(
                id=-i, category=row["categoria"], palette=row["cores"], scope=ESTUDOS,
                state="Estudo", thumb=None, signature=None,
            )
            topics = [
                dict(same, title=t["titulo"], notes=t["texto"], sources=t["fontes"], art=t["arte"], study=row["titulo"])
                for t in row["topicos"]
            ]
            links = {url: name for t in topics for name, url in t["sources"]}
            self.guides.append(
                dict(
                    same,
                    title=row["titulo"],
                    notes="\n\n".join(f"## {t['title']}\n{t['notes']}" for t in topics),
                    sources=[[name, url] for url, name in links.items()],
                    art=topics[0]["art"],
                    topics=topics,
                )
            )
            self.topics += topics

    def projects(self):
        return self.db.execute(
            "SELECT * FROM projects ORDER BY name COLLATE NOCASE"
        ).fetchall()

    def project(self, key):
        row = self.db.execute("SELECT * FROM projects WHERE id=?", (key,)).fetchone()
        if row is None:
            raise ValueError("Projeto não encontrado.")
        return row

    def create(self, name, style="", key=None):
        name, style = field(name, 100), field(style, 8000, True)
        with self.db:
            if key:
                self.project(key)
                self.db.execute(
                    "UPDATE projects SET name=?,style=? WHERE id=?", (name, style, key)
                )
                return key
            return self.db.execute(
                "INSERT INTO projects(name,style) VALUES (?,?)", (name, style)
            ).lastrowid

    def sets(self, scope):
        """Só disponibiliza imagens que continuam aprovadas no projeto de origem."""
        self.project(scope)
        valid = {
            r[0]
            for r in self.db.execute(
                "SELECT id FROM cards WHERE scope=? AND state='Aprovado' AND png IS NOT NULL",
                (scope,),
            )
        }
        result = []
        for name, rules, *ids in self.db.execute(
            "SELECT name,rules,first,second,third FROM reference_sets WHERE project=? ORDER BY name",
            (scope,),
        ):
            keys = [i for i in ids if i in valid]
            if keys:
                result.append(dict(name=name, rules=rules, refs=keys))
        return result

    def _store_set(self, scope, name, rules, keys, replace=False):
        self.project(scope)
        name = field(name, 64)
        rules = field(rules, 1000, True)
        if not 1 <= len(keys) <= 3 or len(set(keys)) != len(keys):
            raise ValueError("Marque de uma a três imagens diferentes.")
        for key in keys:
            if (
                type(key) is not int
                or not self.db.execute(
                    "SELECT 1 FROM cards WHERE id=? AND scope=? AND state='Aprovado' AND png IS NOT NULL",
                    (key, scope),
                ).fetchone()
            ):
                raise ValueError("Use somente imagens aprovadas deste projeto.")
        if replace:
            self.db.execute(
                "DELETE FROM reference_sets WHERE project=? AND name=?", (scope, name)
            )
        if (
            self.db.execute(
                "SELECT count(*) FROM reference_sets WHERE project=?", (scope,)
            ).fetchone()[0]
            >= 500
        ):
            raise ValueError("Limite de 500 conjuntos por projeto.")
        self.db.execute(
            "INSERT INTO reference_sets VALUES(?,?,?,?,?,?)",
            (scope, name, rules, *keys, *([None] * (3 - len(keys)))),
        )

    def save_set(self, scope, name, rules, keys):
        with self.db:
            self._store_set(scope, name, rules, keys, replace=True)

    def members(self, scope):
        """Fichas que o artista juntou por personagem, da mais nova para a mais antiga."""
        return [
            dict(r)
            for r in self.db.execute(
                "SELECT card,name,action,facing,state,title,thumb,"
                "COALESCE((SELECT look FROM versions v WHERE v.card=id),'Normal') AS look FROM members JOIN cards ON id=card "
                "WHERE scope=? AND thumb IS NOT NULL ORDER BY card DESC",
                (scope,),
            )
        ]

    def _join(self, key, member):
        name, action, facing, look = (*member, "Normal")[:4]
        if facing not in FACINGS:
            raise ValueError("Direção desconhecida.")
        look = field(look, 60)
        self.db.execute(
            "INSERT OR REPLACE INTO members VALUES (?,?,?,?)", (key, field(name, 80), field(action, 40), facing)
        )
        self.db.execute("DELETE FROM versions WHERE card=?", (key,))
        if look != "Normal":
            self.db.execute("INSERT INTO versions VALUES (?,?)", (key, look))

    def join(self, key, member):
        """Põe a ficha num personagem. Sem personagem, tira."""
        with self.db:
            if member:
                self._join(key, member)
            else:
                self.db.execute("DELETE FROM members WHERE card=?", (key,))

    def member(self, key):
        """Personagem, ação, direção e versão de uma ficha, ou None."""
        row = self.db.execute(
            "SELECT name,action,facing,COALESCE((SELECT look FROM versions v WHERE v.card=m.card),'Normal') "
            "FROM members m WHERE card=?", (key,)
        ).fetchone()
        return tuple(row) if row else None

    def looks(self, scope, name):
        """Versões do personagem e o que muda em cada uma. Normal é a de sempre."""
        found = {
            r["look"]: r["change"]
            for r in self.db.execute("SELECT look,change FROM looks WHERE project=? AND name=? ORDER BY rowid", (scope, name))
        }
        for m in reversed(self.members(scope)):
            if m["name"] == name and m["look"] != "Normal":
                found.setdefault(m["look"], "")
        return {"Normal": "", **found}

    def _save_look(self, scope, name, look, change):
        look = field(look, 60)
        if look.casefold() == "normal":
            raise ValueError("Escolha outro nome. Normal é a versão de sempre.")
        self.db.execute(
            "INSERT OR REPLACE INTO looks VALUES (?,?,?,?)", (scope, field(name, 80), look, field(change, 4000, True))
        )

    def save_look(self, scope, name, look, change=""):
        self.project(scope)
        with self.db:
            self._save_look(scope, name, look, change)

    def drop_look(self, scope, name, look):
        """Só esquece a versão vazia. As fichas nunca são apagadas aqui."""
        with self.db:
            self.db.execute("DELETE FROM looks WHERE project=? AND name=? AND look=?", (scope, name, look))

    def hits(self, key):
        """Quadros em que o golpe acerta, contando do zero."""
        row = self.db.execute("SELECT frames FROM hits WHERE card=?", (key,)).fetchone()
        return json.loads(row[0]) if row else []

    def _save_hits(self, key, frames):
        if not isinstance(frames, list) or len(frames) > 128 or not all(type(n) is int and 0 <= n < 128 for n in frames):
            raise ValueError("Quadros do golpe inválidos.")
        self.db.execute("DELETE FROM hits WHERE card=?", (key,))
        if frames:
            self.db.execute("INSERT INTO hits VALUES (?,?)", (key, json.dumps(sorted(set(frames)))))

    def save_hits(self, key, frames):
        with self.db:
            self._save_hits(key, frames)

    def parts(self, key):
        """Partes com nome e as cores de cada uma, ou None quando a arte não veio com elas."""
        row = self.db.execute("SELECT parts FROM card_parts WHERE card=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def _save_parts(self, key, parts):
        if not isinstance(parts, dict) or not 1 <= len(parts) <= 20:
            raise ValueError("Partes inválidas.")
        seen = [c for rows in parts.values() if isinstance(rows, list) for c in rows]
        if (
            not all(isinstance(rows, list) and field(name, 30) for name, rows in parts.items())
            or not all(type(c) is str and len(c) == 6 and set(c) <= set("0123456789ABCDEF") for c in seen)
            or len(seen) != len(set(seen))
            or len(seen) > 256
        ):
            raise ValueError("Partes inválidas.")
        self.db.execute("INSERT OR REPLACE INTO card_parts VALUES (?,?)", (key, json.dumps(parts, ensure_ascii=False)))

    def save_parts(self, key, parts):
        with self.db:
            self._save_parts(key, parts)

    def game(self, scope):
        row = self.db.execute("SELECT payload FROM games WHERE project=?", (scope,)).fetchone()
        return json.loads(row[0]) if row else None

    def _save_game(self, scope, data):
        numbers = {k: data[k] for k in ("width", "height", "tall")}
        if not all(type(v) is int and 8 <= v <= 4096 for v in numbers.values()):
            raise ValueError("Use medidas de 8 a 4.096 pixels.")
        self.db.execute(
            "INSERT OR REPLACE INTO games VALUES (?,?)",
            (scope, json.dumps(dict(numbers, kind=field(data["kind"], 40), ways=field(data["ways"], 40)))),
        )

    def save_game(self, scope, data):
        self.project(scope)
        with self.db:
            self._save_game(scope, data)

    def kit(self, scope):
        """Dados do kit de interface, ou None quando o projeto não é um kit."""
        row = self.db.execute("SELECT payload FROM kits WHERE project=?", (scope,)).fetchone()
        return json.loads(row[0]) if row else None

    def _save_kit(self, scope, data):
        extra = data.get("extra") if isinstance(data, dict) else None
        if not isinstance(extra, list) or len(extra) > 200 or data.get("way") not in ("letras", "gpt"):
            raise ValueError("Kit de interface inválido.")
        clean = dict(way=data["way"], extra=[field(n, 60) for n in extra])
        self.db.execute("INSERT OR REPLACE INTO kits VALUES (?,?)", (scope, json.dumps(clean, ensure_ascii=False)))

    def save_kit(self, scope, data):
        self.project(scope)
        with self.db:
            self._save_kit(scope, data)

    def kit_pieces(self, scope):
        """Fichas do kit, da mais nova para a mais antiga."""
        return [
            dict(r) for r in self.db.execute(
                "SELECT k.card,k.piece,c.title,c.state,c.thumb FROM kit_pieces k JOIN cards c ON c.id=k.card "
                "WHERE c.scope=? AND c.thumb IS NOT NULL ORDER BY k.card DESC", (scope,)
            )
        ]

    def _put_piece(self, key, piece):
        self.db.execute("INSERT OR REPLACE INTO kit_pieces VALUES (?,?)", (key, field(piece, 60)))

    def put_piece(self, key, piece):
        """Diz que peça do kit a ficha é. Sem peça, tira do kit."""
        with self.db:
            if piece:
                self._put_piece(key, piece)
            else:
                self.db.execute("DELETE FROM kit_pieces WHERE card=?", (key,))

    def kit_piece(self, key):
        row = self.db.execute("SELECT piece FROM kit_pieces WHERE card=?", (key,)).fetchone()
        return row[0] if row else None

    def remove_set(self, scope, name):
        with self.db:
            self.db.execute(
                "DELETE FROM reference_sets WHERE project=? AND name=?", (scope, name)
            )

    def items(self, scope):
        if scope == ESTUDOS:
            return self.guides
        return [
            dict(r)
            for r in self.db.execute(
                "SELECT id,title,category,notes,state,scope,thumb,signature,palette,"
                " COALESCE((SELECT purpose FROM purposes WHERE card=cards.id),CASE WHEN thumb IS NULL THEN CASE WHEN category LIKE 'Estudo%' THEN 'Estudo' ELSE 'Nota' END WHEN state='Referência' THEN 'Referência' ELSE 'Arte' END) AS purpose,"
                " EXISTS(SELECT 1 FROM pieces WHERE card=cards.id) AS layered FROM cards WHERE scope=? ORDER BY id DESC",
                (scope,),
            )
        ]

    def original(self, key):
        return self.db.execute("SELECT png FROM cards WHERE id=?", (key,)).fetchone()[0]

    def _insert(self, scope, data, raw=None):
        if scope != PESSOAL:
            self.project(scope)
        key = self.db.execute(
            "INSERT INTO cards(scope,title,category,notes,state,png,thumb,signature,palette) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (scope, *check(data).values(), *prepare(raw)),
        ).lastrowid

        self._purpose(key, data)
        return key

    def _purpose(self, key, data):
        purpose = data.get("purpose") or (
            "Referência" if data["state"] == "Referência" else "Arte"
        )
        if purpose not in ("Arte", "Nota", "Referência", "Estudo"):
            raise ValueError("Uso de ficha inválido.")
        self.db.execute(
            "INSERT OR REPLACE INTO purposes SELECT id,CASE WHEN thumb IS NULL THEN CASE WHEN category LIKE 'Estudo%' OR ?='Estudo' THEN 'Estudo' ELSE 'Nota' END ELSE ? END FROM cards WHERE id=?",
            (purpose, purpose, key),
        )

    def add(self, scope, data, raw=None):
        with self.db:
            return self._insert(scope, data, raw)

    def piece(self, key):
        from savepoint.atelie.arte import Piece, decode

        row = self.db.execute(
            "SELECT packed FROM pieces WHERE card=?", (key,)
        ).fetchone()
        return Piece.unpack(row[0]) if row else Piece(decode(self.original(key)))

    def _store_piece(self, scope, data, doc):
        from savepoint.atelie.arte import encode

        raw = doc.pack()
        if len(raw) > 128 * 1024**2:
            raise ValueError("Composição acima do limite de 128 MB.")
        key = self._insert(scope, data, encode(doc.render()))
        self.db.execute("INSERT INTO pieces VALUES(?,?)", (key, raw))
        return key

    def save_piece(self, scope, data, doc):
        with self.db:
            return self._store_piece(scope, data, doc)

    def delete_project(self, scope):
        self.project(scope)
        with self.db:
            self.db.execute("DELETE FROM cards WHERE scope=?", (scope,))
            self.db.execute("DELETE FROM projects WHERE id=?", (scope,))

    def edit(self, key, data):
        with self.db:
            self.db.execute(
                "UPDATE cards SET title=?,category=?,notes=?,state=? WHERE id=?",
                (*check(data).values(), key),
            )

            if "purpose" in data:
                self._purpose(key, data)

    def remove(self, key):
        with self.db:
            self.db.execute("DELETE FROM cards WHERE id=?", (key,))

    def export(self, scope, path, approved_only=False):
        project = self.project(scope)
        manifest = dict(
            version=2, name=project["name"], style=project["style"], cards=[]
        )
        sql_where = "scope=?" + (
            " AND state='Aprovado' AND png IS NOT NULL" if approved_only else ""
        )
        if approved_only:
            manifest["style"] = ""
        total_cards = self.db.execute(
            "SELECT count(*) FROM cards WHERE " + sql_where, (scope,)
        ).fetchone()[0]
        if not total_cards and approved_only:
            raise ValueError("Este projeto ainda não tem imagens aprovadas.")
        if total_cards > 3000:
            raise ValueError("Limite de 3.000 fichas por pacote.")
        with tempfile.NamedTemporaryFile(dir=Path(path).parent, delete=False) as tmp:
            pending = Path(tmp.name)
        try:
            total = 0
            indices = {}
            with zipfile.ZipFile(pending, "w") as z:
                for i, r in enumerate(
                    self.db.execute(
                        "SELECT * FROM cards WHERE " + sql_where + " ORDER BY id",
                        (scope,),
                    )
                ):
                    indices[r["id"]] = i
                    item = check(r)
                    purpose = self.db.execute(
                        "SELECT purpose FROM purposes WHERE card=?", (r["id"],)
                    ).fetchone()
                    if purpose:
                        item["purpose"] = purpose[0]
                    member = self.member(r["id"])
                    if member and not approved_only:
                        item["member"], item["look"] = list(member[:3]), member[3]
                        item["hits"] = self.hits(r["id"])
                    if not approved_only and (parts := self.parts(r["id"])):
                        item["parts"] = parts
                    if not approved_only and (part := self.kit_piece(r["id"])):
                        item["kit"] = part
                    if approved_only:
                        item["notes"] = ""
                    item["image"] = r["png"] is not None
                    piece = self.db.execute(
                        "SELECT packed FROM pieces WHERE card=?", (r["id"],)
                    ).fetchone()
                    if piece:
                        item["layered"] = True
                        packed = piece[0]
                        if approved_only:
                            from savepoint.atelie.arte import Piece, Frame

                            doc = Piece.unpack(packed)
                            flat = Piece(doc.render(0))
                            flat.frames = [
                                Frame([doc.render(n)], frm.ms)
                                for n, frm in enumerate(doc.frames)
                            ]
                            packed = flat.pack()
                        total += len(packed)
                        z.writestr(f"pieces/{i}.zip", packed)
                    elif item["image"]:
                        total += len(r["png"])
                        z.writestr(f"images/{i}.png", r["png"])
                    manifest["cards"].append(item)
                if not approved_only:
                    manifest["sets"] = [
                        dict(s, refs=[indices[k] for k in s["refs"]])
                        for s in self.sets(scope)
                    ]
                    manifest["looks"] = [
                        list(r) for r in self.db.execute("SELECT name,look,change FROM looks WHERE project=?", (scope,))
                    ]
                    manifest["game"] = self.game(scope)
                    manifest["kit"] = self.kit(scope)
                meta = json.dumps(manifest, ensure_ascii=False).encode()
                if len(meta) > 16 * 1024**2 or total + len(meta) > MAX_BUNDLE:
                    raise ValueError(
                        "Projeto grande demais para este formato de pacote."
                    )
                z.writestr("project.json", meta)
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)

    def restore(self, path):
        # Lê as entradas conhecidas diretamente, sem extrair caminhos fornecidos no pacote.
        with zipfile.ZipFile(path) as z:
            if (
                len(z.infolist()) > 3001
                or len(z.namelist()) != len(set(z.namelist()))
                or sum(x.file_size for x in z.infolist()) > MAX_BUNDLE
                or z.getinfo("project.json").file_size > 16 * 1024**2
            ):
                raise ValueError("Pacote inválido ou grande demais.")
            meta = json.loads(z.read("project.json"))
            if (
                meta["version"] not in (1, 2)
                or not isinstance(meta["cards"], list)
                or len(meta["cards"]) > 3000
            ):
                raise ValueError("Formato de projeto incompatível.")
            if not all(isinstance(item, dict) for item in meta["cards"]):
                raise ValueError("Formato de projeto incompatível.")
            name, style = field(meta["name"], 100), field(meta["style"], 8000, True)
            budget = MAX_IMPORT
            names = {r["name"].casefold() for r in self.projects()}
            base, count = name, 1
            while name.casefold() in names:
                count += 1
                name = f"{base[:90]} ({count})"
            with self.db:
                key = self.db.execute(
                    "INSERT INTO projects(name,style) VALUES (?,?)", (name, style)
                ).lastrowid
                ids = []
                for i, item in enumerate(meta["cards"]):
                    if meta["version"] == 2 and item.get("layered"):
                        from savepoint.atelie.arte import Piece

                        part = f"pieces/{i}.zip"
                        if z.getinfo(part).file_size > 128 * 1024**2:
                            raise ValueError("Composição grande demais.")
                        doc = Piece.unpack(z.read(part))
                        budget -= sum(d.cost() for d in [doc, *doc.boards])
                        if budget < 0:
                            raise ValueError("Pacote com imagens demais para abrir com segurança.")
                        ids.append(self._store_piece(key, item, doc))
                        continue
                    raw = None
                    if item["image"]:
                        img = f"images/{i}.png"
                        if not 0 < z.getinfo(img).file_size <= MAX_IMAGE:
                            raise ValueError("Imagem inválida.")
                        raw = z.read(img)
                        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as src:
                            budget -= src.width * src.height
                        if budget < 0:
                            raise ValueError("Pacote com imagens demais para abrir com segurança.")
                    ids.append(self._insert(key, item, raw))
                for card, item in zip(ids, meta["cards"]):
                    if item.get("parts"):
                        self._save_parts(card, item["parts"])
                    if item.get("kit"):
                        self._put_piece(card, item["kit"])
                    if member := item.get("member"):
                        if not isinstance(member, list) or len(member) != 3:
                            raise ValueError("Personagem inválido no pacote.")
                        self._join(card, (*member, item.get("look") or "Normal"))
                        self._save_hits(card, item.get("hits") or [])
                extra = meta.get("looks") or []
                if not isinstance(extra, list) or len(extra) > 2000 or not all(isinstance(r, list) and len(r) == 3 for r in extra):
                    raise ValueError("Versões inválidas no pacote.")
                for row in extra:
                    self._save_look(key, *row)
                if game := meta.get("game"):
                    if not isinstance(game, dict) or not {"width", "height", "tall", "kind", "ways"} <= set(game):
                        raise ValueError("Ficha do jogo inválida no pacote.")
                    self._save_game(key, game)
                if kit := meta.get("kit"):
                    self._save_kit(key, kit)
                groups = meta.get("sets", [])
                if not isinstance(groups, list) or len(groups) > 500:
                    raise ValueError("Lista de referências inválida.")
                for group in groups:
                    refs = group["refs"]
                    if (
                        not isinstance(refs, list)
                        or not 1 <= len(refs) <= 3
                        or any(
                            type(i) is not int or not 0 <= i < len(ids) for i in refs
                        )
                    ):
                        raise ValueError("Referências inválidas.")
                    self._store_set(
                        key, group["name"], group["rules"], [ids[i] for i in refs]
                    )
                return key
