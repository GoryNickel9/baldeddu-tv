"""Owner-only, append-only evaluation. No access to recommendation or watch state."""
import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path


def _blind_scores(rows, answers):
    results = []
    for model in rows[0]["predictions"]:
        counts = {}
        shared = [0, 0]
        for row, (primary, _) in zip(rows, answers):
            predicted = row["predictions"][model]
            if primary and predicted:
                tally = counts.setdefault(primary, [0, 0])
                tally[0] += int(primary == predicted)
                tally[1] += 1
                if all(row["predictions"].values()):
                    shared[0] += int(primary == predicted)
                    shared[1] += 1
        results.append(dict(model=model, counts=counts, shared=shared))
    return results


def blind_review(user, body=None):
    if not ACCOUNTS or not user or setup["needed"] or user != settings_owner():
        return 403, {"error": "Accesso riservato al proprietario."}
    folder = Path(STATE) / "blind-review"
    try:
        raw = (folder / "blind-v1.json").read_bytes()
        revision = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw)
        rows, categories = data["rows"], data["categories"]
        if len(rows) != 500 or len({r["id"] for r in rows}) != 500:
            raise ValueError()
        with closing(sqlite3.connect(folder / "reviews.sqlite3")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS reviews (
                owner TEXT, revision TEXT, position INTEGER, video TEXT,
                main TEXT, secondary TEXT, saved TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(owner, revision, position), UNIQUE(owner, revision, video))""")
            answers = db.execute("SELECT main, secondary FROM reviews WHERE owner=? AND revision=? "
                                 "ORDER BY position", (user, revision)).fetchall()
            pos = len(answers)
            if body is not None:
                if pos >= len(rows) or body.get("revision") != revision or body.get("id") != rows[pos]["id"]:
                    return 409, {"error": "Sessione aggiornata. Ricarica per riprendere."}
                main, second = body.get("main"), body.get("secondary")
                if not ((main in categories and (second is None or second in categories and second != main))
                        or (body.get("insufficient") is True and main is None and second is None)):
                    return 400, {"error": "Controlla le categorie selezionate."}
                db.execute("INSERT INTO reviews(owner,revision,position,video,main,secondary) VALUES(?,?,?,?,?,?)",
                           (user, revision, pos, rows[pos]["id"], main, second))
                answers.append((main, second))
                pos += 1
            view = dict(done=pos, total=len(rows), revision=revision, categories=categories)
            if pos < len(rows):
                view["video"] = {key: rows[pos][key] for key in ("id","title","channel","description","seconds")}
            else:
                view.update(results=_blind_scores(rows, answers), insufficient=sum(not m for m,_ in answers),
                            accepted=data["accepted"], population=data["population"])
            return 200, view
    except (OSError, sqlite3.Error, KeyError, TypeError, ValueError):
        return 503, {"error": "Validazione non disponibile. Riprova più tardi."}
