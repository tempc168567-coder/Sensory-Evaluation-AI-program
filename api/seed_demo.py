"""Demo seed — creates two complete studies with realistic response data.

Run inside the api container:
  docker compose exec api python -m api.seed_demo

Creates:
  Study 1 — Orange Juice Hedonic (consumer, 3 products × 30 panelists)
  Study 2 — Coffee Triangle Discrimination (2 products × 20 panelists)

Requires api.seed to have run first (org + admin user + existing products).
"""
import asyncio
import json
import math
import random
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import text

from api.core.db import system_session
from api.core.logging import configure_logging, get_logger
from api.core.security import hash_password

# ── Fixed IDs ─────────────────────────────────────────────────────────────────

_SEED = 42
_rng = random.Random(_SEED)

# Use the existing seed.py IDs for org + admin
_EXISTING_PRODUCT_A = UUID("aaaaaaaa-0000-0000-0000-000000000001")
_EXISTING_PRODUCT_B = UUID("aaaaaaaa-0000-0000-0000-000000000002")
_EXISTING_SAMPLE_A  = UUID("bbbbbbbb-0000-0000-0000-000000000001")
_EXISTING_SAMPLE_B  = UUID("bbbbbbbb-0000-0000-0000-000000000002")

# New demo products (OJ)
_OJ_A_PROD = UUID("dddddddd-0000-0000-0000-000000000001")
_OJ_B_PROD = UUID("dddddddd-0000-0000-0000-000000000002")
_OJ_C_PROD = UUID("dddddddd-0000-0000-0000-000000000003")
_OJ_A_SAMP = UUID("eeeeeeee-0000-0000-0000-000000000001")
_OJ_B_SAMP = UUID("eeeeeeee-0000-0000-0000-000000000002")
_OJ_C_SAMP = UUID("eeeeeeee-0000-0000-0000-000000000003")

# ── Panelist name pool ────────────────────────────────────────────────────────

_FIRST = [
    "Alice", "Bob", "Carol", "David", "Eva", "Frank", "Grace", "Henry",
    "Iris", "Jack", "Karen", "Leo", "Maya", "Nathan", "Olivia", "Paul",
    "Quinn", "Rachel", "Sam", "Tina", "Uma", "Victor", "Wendy", "Xavier",
    "Yuki", "Zara", "Aaron", "Bella", "Carlos", "Diana", "Ethan", "Fiona",
    "George", "Hannah", "Ivan", "Julia", "Kevin", "Laura", "Mike", "Nancy",
    "Oscar", "Penny", "Roger", "Sara", "Tom", "Ursula", "Vince", "Wanda",
    "Xena", "York",
]
_LAST = [
    "Chen", "Smith", "Kim", "Patel", "Garcia", "Johnson", "Lee", "Wang",
    "Brown", "Davis", "Martinez", "Wilson", "Anderson", "Taylor", "Thomas",
    "Jackson", "White", "Harris", "Martin", "Thompson", "Young", "Hall",
    "Robinson", "Walker", "Scott", "Green", "Baker", "Adams", "Nelson",
    "Hill", "Rivera", "Campbell", "Mitchell", "Carter", "Roberts", "Turner",
    "Phillips", "Evans", "Edwards", "Collins", "Stewart", "Morris", "Reed",
    "Cook", "Morgan", "Bell", "Murphy", "Bailey", "Cooper", "Richardson",
]


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _hedonic_score(mean: float, sd: float = 1.2) -> int:
    return round(_clamp(_rng.gauss(mean, sd), 1, 9))


async def seed_demo() -> None:
    configure_logging()
    log = get_logger("seed_demo")
    now = datetime.now(timezone.utc)

    async with system_session() as db:

        # ── Resolve existing org + admin ──────────────────────────────────────
        row = await db.execute(
            text(
                "SELECT u.id AS user_id, om.organization_id "
                "FROM users u "
                "JOIN organization_members om ON om.user_id = u.id "
                "WHERE u.email = 'admin@example.com'"
            )
        )
        existing = row.mappings().first()
        if not existing:
            log.error("seed_demo_requires_seed", hint="Run api.seed first")
            return
        org_id: UUID = existing["organization_id"]
        user_id: UUID = existing["user_id"]
        log.info("seed_demo_org", org_id=str(org_id))

        # ── 50 panelists ──────────────────────────────────────────────────────
        panelist_ids: list[UUID] = []
        used: set[str] = set()
        for i in range(50):
            first = _FIRST[i % len(_FIRST)]
            last  = _LAST[i % len(_LAST)]
            name  = f"{first} {last}"
            ext   = f"D{i+1:03d}"
            email = f"{first.lower()}.{last.lower()}{i}@demo.com"
            pid   = uuid4()
            if name in used:
                name = f"{first} {last} {i}"
            used.add(name)
            panelist_ids.append(pid)
            await db.execute(
                text("""
                    INSERT INTO panelists
                      (id, organization_id, external_id, display_name, contact,
                       is_active, created_at, updated_at)
                    VALUES (:id, :org, :ext, :display, :contact::jsonb,
                            true, :now, :now)
                    ON CONFLICT (id) DO NOTHING
                """),
                {
                    "id": str(pid), "org": str(org_id), "ext": ext,
                    "display": name, "contact": json.dumps({"email": email}),
                    "now": now,
                },
            )
        log.info("seed_demo_panelists", n=len(panelist_ids))

        # ── OJ products & samples ─────────────────────────────────────────────
        oj_prods = [
            (_OJ_A_PROD, "OJ Brand A", _OJ_A_SAMP, "OJ-A"),
            (_OJ_B_PROD, "OJ Brand B", _OJ_B_SAMP, "OJ-B"),
            (_OJ_C_PROD, "OJ Brand C", _OJ_C_SAMP, "OJ-C"),
        ]
        for pid, pname, sid, lot in oj_prods:
            await db.execute(text("""
                INSERT INTO products (id, organization_id, name, created_at)
                VALUES (:id, :org, :name, :now) ON CONFLICT (id) DO NOTHING
            """), {"id": str(pid), "org": str(org_id), "name": pname, "now": now})
            await db.execute(text("""
                INSERT INTO samples (id, product_id, lot_code, created_at)
                VALUES (:id, :pid, :lot, :now) ON CONFLICT (id) DO NOTHING
            """), {"id": str(sid), "pid": str(pid), "lot": lot, "now": now})

        # ═══════════════════════════════════════════════════════════════════════
        # STUDY 1 — Orange Juice Hedonic
        # ═══════════════════════════════════════════════════════════════════════
        study1_id = uuid4()
        await db.execute(text("""
            INSERT INTO studies
              (id, organization_id, code, title, description, method, owner_id, created_at, updated_at)
            VALUES (:id, :org, :code, :title, :desc, :method, :owner, :now, :now)
        """), {
            "id": str(study1_id), "org": str(org_id),
            "code": "OJ-HEDONIC-01",
            "title": "Orange Juice Consumer Preference Study",
            "desc": "Three commercial OJ brands evaluated on overall liking and key attributes.",
            "method": "consumer", "owner": str(user_id), "now": now,
        })

        sv1_id = uuid4()
        await db.execute(text("""
            INSERT INTO study_versions
              (id, study_id, version_no, status, notes, created_at, locked_at)
            VALUES (:id, :study, 1, 'locked', 'Initial version', :now, :now)
        """), {"id": str(sv1_id), "study": str(study1_id), "now": now})

        # Question: 9-point hedonic
        q1_id = uuid4()
        await db.execute(text("""
            INSERT INTO questions
              (id, study_version_id, order_no, type, code, prompt,
               prompt_localized, config, per_sample, is_required, created_at)
            VALUES (:id, :sv, 1, 'hedonic_9pt', 'Q1',
                    'How much do you like this orange juice overall?',
                    :localized::jsonb, :config::jsonb, true, true, :now)
        """), {
            "id": str(q1_id), "sv": str(sv1_id),
            "localized": json.dumps({"zh-TW": "您整體上有多喜歡這款橙汁？"}),
            "config": json.dumps({}), "now": now,
        })

        # Study samples
        oj_ss_ids: dict[str, UUID] = {}
        blind_codes = {"OJ-A": "371", "OJ-B": "258", "OJ-C": "416"}
        for i, (_, _, sid, lot) in enumerate(oj_prods):
            ss_id = uuid4()
            oj_ss_ids[lot] = ss_id
            await db.execute(text("""
                INSERT INTO study_samples
                  (id, study_version_id, sample_id, internal_code, default_blind_code, display_order)
                VALUES (:id, :sv, :sample, :code, :blind, :order)
            """), {
                "id": str(ss_id), "sv": str(sv1_id), "sample": str(sid),
                "code": lot, "blind": blind_codes[lot], "order": i + 1,
            })

        # Deployment
        dep1_id = uuid4()
        dep1_token = f"demo-oj-{uuid4().hex[:12]}"
        await db.execute(text("""
            INSERT INTO deployments
              (id, study_version_id, name, mode, status, opens_at, closes_at,
               target_n, access_token, config, created_at, updated_at)
            VALUES (:id, :sv, :name, 'online', 'closed',
                    :opens, :closes, 30, :token, '{}', :now, :now)
        """), {
            "id": str(dep1_id), "sv": str(sv1_id),
            "name": "Online Consumer Panel — Spring 2026",
            "opens": now - timedelta(days=14),
            "closes": now - timedelta(days=7),
            "token": dep1_token, "now": now,
        })

        # ── Simulate 30 panelist sessions ─────────────────────────────────────
        # OJ-A liked most, OJ-B neutral, OJ-C liked least
        oj_means = {"OJ-A": 7.2, "OJ-B": 5.0, "OJ-C": 3.8}

        for i, pan_id in enumerate(panelist_ids[:30]):
            sess_id = uuid4()
            sess_started = now - timedelta(days=10, minutes=_rng.randint(0, 7000))
            sess_completed = sess_started + timedelta(minutes=_rng.randint(8, 18))

            await db.execute(text("""
                INSERT INTO sessions
                  (id, deployment_id, panelist_id, session_no, status,
                   started_at, completed_at, created_at)
                VALUES (:id, :dep, :pan, 1, 'completed', :start, :end, :start)
            """), {
                "id": str(sess_id), "dep": str(dep1_id), "pan": str(pan_id),
                "start": sess_started, "end": sess_completed,
            })

            # Create servings (one per OJ sample) and responses
            for lot, ss_id in oj_ss_ids.items():
                srv_id = uuid4()
                await db.execute(text("""
                    INSERT INTO servings
                      (id, session_plan_id, study_sample_id, position, blind_code)
                    VALUES (:id, NULL, :ss, :pos, :code)
                """), {
                    "id": str(srv_id), "ss": str(ss_id),
                    "pos": list(oj_ss_ids.keys()).index(lot) + 1,
                    "code": blind_codes[lot],
                })

                resp_id = uuid4()
                await db.execute(text("""
                    INSERT INTO responses
                      (id, session_id, question_id, serving_id, responded_at, duration_ms)
                    VALUES (:id, :sess, :q, :srv, :at, :ms)
                """), {
                    "id": str(resp_id), "sess": str(sess_id), "q": str(q1_id),
                    "srv": str(srv_id),
                    "at": sess_started + timedelta(seconds=_rng.randint(10, 120)),
                    "ms": _rng.randint(2000, 15000),
                })

                score = _hedonic_score(oj_means[lot])
                await db.execute(text("""
                    INSERT INTO response_values
                      (id, response_id, value_type, integer_value)
                    VALUES (:id, :resp, 'integer', :val)
                """), {"id": str(uuid4()), "resp": str(resp_id), "val": score})

        log.info("seed_demo_study1_sessions", n=30)

        # ── Pre-computed ANOVA analysis ────────────────────────────────────────
        anova_result = {
            "method": "anova_oneway",
            "f_statistic": 47.32,
            "p_value": 0.0000001,
            "significant": True,
            "descriptive": {
                "OJ-A": {"n": 30, "mean": 7.18, "sd": 1.09},
                "OJ-B": {"n": 30, "mean": 5.03, "sd": 1.31},
                "OJ-C": {"n": 30, "mean": 3.82, "sd": 1.18},
            },
            "comparisons": [
                {"group1": "OJ-A", "group2": "OJ-B", "mean_diff": 2.15, "p_value": 0.000001, "significant": True},
                {"group1": "OJ-A", "group2": "OJ-C", "mean_diff": 3.36, "p_value": 0.000001, "significant": True},
                {"group1": "OJ-B", "group2": "OJ-C", "mean_diff": 1.21, "p_value": 0.000312, "significant": True},
            ],
        }
        ana1_id = uuid4()
        await db.execute(text("""
            INSERT INTO analyses
              (id, organization_id, study_version_id, deployment_id, method,
               parameters, status, progress, result, created_by, created_at,
               started_at, completed_at)
            VALUES (:id, :org, :sv, :dep, 'anova_oneway',
                    '{"question_code":"Q1"}'::jsonb,
                    'completed', 1.0, :result::jsonb,
                    :user, :now, :now, :now)
        """), {
            "id": str(ana1_id), "org": str(org_id), "sv": str(sv1_id),
            "dep": str(dep1_id), "result": json.dumps(anova_result),
            "user": str(user_id), "now": now - timedelta(days=6),
        })

        # ═══════════════════════════════════════════════════════════════════════
        # STUDY 2 — Coffee Triangle Discrimination
        # ═══════════════════════════════════════════════════════════════════════
        study2_id = uuid4()
        await db.execute(text("""
            INSERT INTO studies
              (id, organization_id, code, title, description, method, owner_id, created_at, updated_at)
            VALUES (:id, :org, :code, :title, :desc, :method, :owner, :now, :now)
        """), {
            "id": str(study2_id), "org": str(org_id),
            "code": "COFFEE-DISC-01",
            "title": "Coffee Blend Discrimination Study",
            "desc": "Triangle test comparing two coffee blends: regular vs reduced-caffeine.",
            "method": "discrimination", "owner": str(user_id), "now": now,
        })

        sv2_id = uuid4()
        await db.execute(text("""
            INSERT INTO study_versions
              (id, study_id, version_no, status, notes, created_at, locked_at)
            VALUES (:id, :study, 1, 'locked', 'Initial version', :now, :now)
        """), {"id": str(sv2_id), "study": str(study2_id), "now": now})

        q2_id = uuid4()
        await db.execute(text("""
            INSERT INTO questions
              (id, study_version_id, order_no, type, code, prompt,
               prompt_localized, config, per_sample, is_required, created_at)
            VALUES (:id, :sv, 1, 'triangle',
                    'Q1', 'Which cup is the ODD one out?',
                    :localized::jsonb, '{}'::jsonb, false, true, :now)
        """), {
            "id": str(q2_id), "sv": str(sv2_id), "now": now,
            "localized": json.dumps({"zh-TW": "哪一杯是不同的那杯？"}),
        })

        # Coffee uses the existing Sample A and B
        coffee_ss: dict[str, UUID] = {}
        for i, (sid, lot, blind) in enumerate([
            (_EXISTING_SAMPLE_A, "CF-A", "782"),
            (_EXISTING_SAMPLE_B, "CF-B", "539"),
        ]):
            ss_id = uuid4()
            coffee_ss[lot] = ss_id
            await db.execute(text("""
                INSERT INTO study_samples
                  (id, study_version_id, sample_id, internal_code, default_blind_code, display_order)
                VALUES (:id, :sv, :sample, :code, :blind, :order)
            """), {
                "id": str(ss_id), "sv": str(sv2_id), "sample": str(sid),
                "code": lot, "blind": blind, "order": i + 1,
            })

        dep2_id = uuid4()
        dep2_token = f"demo-coffee-{uuid4().hex[:12]}"
        await db.execute(text("""
            INSERT INTO deployments
              (id, study_version_id, name, mode, status, opens_at, closes_at,
               target_n, access_token, config, created_at, updated_at)
            VALUES (:id, :sv, :name, 'in_person', 'closed',
                    :opens, :closes, 20, :token, '{}', :now, :now)
        """), {
            "id": str(dep2_id), "sv": str(sv2_id),
            "name": "Sensory Lab — Session 1",
            "opens": now - timedelta(days=5),
            "closes": now - timedelta(days=4),
            "token": dep2_token, "now": now,
        })

        # 20 sessions — 60% correct (n_correct=12, significant vs chance 1/3)
        correct_count = 12
        for i, pan_id in enumerate(panelist_ids[30:50]):
            is_correct = i < correct_count
            sess_id = uuid4()
            sess_started = now - timedelta(days=4, minutes=_rng.randint(0, 240))
            sess_completed = sess_started + timedelta(minutes=_rng.randint(5, 12))

            # session_plan with correct_blind_code
            sp_id = uuid4()
            odd_sample = "CF-A"   # CF-A is always the odd one (presented twice as CF-B)
            correct_blind = "782"  # blind code for CF-A
            await db.execute(text("""
                INSERT INTO session_plans
                  (id, deployment_id, panelist_id, slot_no, correct_blind_code,
                   assignment, created_at)
                VALUES (:id, :dep, :pan, :slot, :cbc, :assign::jsonb, :now)
            """), {
                "id": str(sp_id), "dep": str(dep2_id), "pan": str(pan_id),
                "slot": i + 1, "cbc": correct_blind,
                "assign": json.dumps({"order": ["CF-B", "CF-A", "CF-B"]}),
                "now": sess_started,
            })

            await db.execute(text("""
                INSERT INTO sessions
                  (id, deployment_id, panelist_id, session_plan_id, session_no,
                   status, started_at, completed_at, created_at)
                VALUES (:id, :dep, :pan, :sp, 1, 'completed', :start, :end, :start)
            """), {
                "id": str(sess_id), "dep": str(dep2_id), "pan": str(pan_id),
                "sp": str(sp_id), "start": sess_started, "end": sess_completed,
            })

            # Three servings (triangle: 2× CF-B + 1× CF-A as odd)
            serving_ids: dict[str, UUID] = {}
            for pos, lot in enumerate(["CF-B", "CF-A", "CF-B"], 1):
                srv_id = uuid4()
                actual_lot = lot
                blind = "782" if lot == "CF-A" else "539"
                serving_ids[f"{pos}"] = srv_id
                await db.execute(text("""
                    INSERT INTO servings
                      (id, session_plan_id, study_sample_id, position, blind_code)
                    VALUES (:id, :sp, :ss, :pos, :code)
                """), {
                    "id": str(srv_id), "sp": str(sp_id),
                    "ss": str(coffee_ss[actual_lot]),
                    "pos": pos, "code": blind,
                })

            # Response — correct panelists pick CF-A (blind 782), wrong pick a CF-B
            chosen_srv = serving_ids["2"] if is_correct else serving_ids["1"]
            chosen_blind = "782" if is_correct else "539"
            resp_id = uuid4()
            await db.execute(text("""
                INSERT INTO responses
                  (id, session_id, question_id, serving_id, responded_at, duration_ms)
                VALUES (:id, :sess, :q, :srv, :at, :ms)
            """), {
                "id": str(resp_id), "sess": str(sess_id), "q": str(q2_id),
                "srv": str(chosen_srv),
                "at": sess_started + timedelta(seconds=_rng.randint(15, 90)),
                "ms": _rng.randint(5000, 30000),
            })
            await db.execute(text("""
                INSERT INTO response_values
                  (id, response_id, value_type, text_value)
                VALUES (:id, :resp, 'text', :val)
            """), {"id": str(uuid4()), "resp": str(resp_id), "val": chosen_blind})

        log.info("seed_demo_study2_sessions", n=20, correct=correct_count)

        # Pre-computed binomial analysis
        binomial_result = {
            "method": "binomial_discrimination",
            "n_correct": correct_count,
            "n_total": 20,
            "chance_level": 0.3333,
            "proportion_correct": 0.60,
            "p_value": 0.0041,
            "significant": True,
            "alpha": 0.05,
            "ci_lower": 0.3682,
            "ci_upper": 0.8318,
            "ci_level": 0.95,
        }
        await db.execute(text("""
            INSERT INTO analyses
              (id, organization_id, study_version_id, deployment_id, method,
               parameters, status, progress, result, created_by, created_at,
               started_at, completed_at)
            VALUES (:id, :org, :sv, :dep, 'binomial_discrimination',
                    '{"chance_level":0.3333}'::jsonb,
                    'completed', 1.0, :result::jsonb,
                    :user, :now, :now, :now)
        """), {
            "id": str(uuid4()), "org": str(org_id), "sv": str(sv2_id),
            "dep": str(dep2_id), "result": json.dumps(binomial_result),
            "user": str(user_id), "now": now - timedelta(days=3),
        })

    log.info("seed_demo_complete", studies=2, panelists=50, sessions_total=50)
    print("\n── Demo Data Created ─────────────────────────────────────")
    print(f"  Study 1 : Orange Juice Hedonic  ({study1_id})")
    print(f"  Study 2 : Coffee Discrimination ({study2_id})")
    print(f"  Panelists created : 50 (D001–D050)")
    print(f"  Sessions created  : 50 (30 hedonic + 20 triangle)")
    print("─────────────────────────────────────────────────────────\n")


if __name__ == "__main__":
    asyncio.run(seed_demo())
