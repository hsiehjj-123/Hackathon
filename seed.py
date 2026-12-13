from datetime import timedelta

from models import Report, db, utcnow

DEMO_REPORTS = [
    {
        "minutes_ago": 12,
        "reporter_name": "Marine Parade Town Council",
        "resident_name": "Mr. Tan Ah Kow",
        "address": "Blk 45 Marine Parade #05-12",
        "urgency_score": 9,
        "concerns": ["Not seen for 2 weeks", "Lights always off", "Unanswered calls (3x)"],
        "ai_reasoning": "Prolonged absence, no electricity usage and repeated unanswered calls point to an immediate safety risk.",
        "status": "Pending Review",
        "raw_text": "Mr Tan at Blk 45 Marine Parade #05-12 hasn't been seen in 2 weeks. His lights are always off and three calls went unanswered.",
    },
    {
        "minutes_ago": 35,
        "reporter_name": "Senior Activity Centre",
        "resident_name": "Mr. Rajaratnam Selvam",
        "address": "Blk 301 Clementi Ave 4 #02-117",
        "urgency_score": 8,
        "concerns": ["Recent fall", "Bedbound", "No caregiver at home"],
        "ai_reasoning": "A recent fall combined with limited mobility and no caregiver at home indicates high risk of an untreated injury.",
        "status": "Pending Review",
        "raw_text": "Mr Rajaratnam fell at home last week. He is bedbound and there is no caregiver with him during the day.",
    },
    {
        "minutes_ago": 95,
        "reporter_name": "Neighbour (Bedok)",
        "resident_name": "Mdm. Siti binte Ahmad",
        "address": "Blk 12 Bedok North Ave 2 #08-41",
        "urgency_score": 7,
        "concerns": ["Strong smell from unit", "Not seen for 1 week"],
        "ai_reasoning": "A persistent smell and a week without sightings warrant a same-day welfare check.",
        "status": "Assigned",
        "raw_text": "My neighbour Mdm Siti at Blk 12 Bedok North Ave 2 has not been seen for a week and there is a strong smell from her unit.",
    },
    {
        "minutes_ago": 240,
        "reporter_name": "Neighbour (Tampines)",
        "resident_name": "Unknown",
        "address": "Blk 501 Tampines St 51",
        "urgency_score": 4,
        "concerns": ["Hoarding / clutter", "Not seen recently"],
        "ai_reasoning": "Early warning signs of hoarding and reduced activity; the resident's identity is not yet confirmed.",
        "status": "Pending Review",
        "raw_text": "The unit at Blk 501 Tampines St 51 has piles of clutter and I haven't seen the elderly man who lives there for a while.",
    },
    {
        "minutes_ago": 300,
        "reporter_name": "Community Nurse",
        "resident_name": "Mdm. Wong Mei Ling",
        "address": "Blk 88 Toa Payoh Lor 4 #11-06",
        "urgency_score": 5,
        "concerns": ["Missed medication refill", "Lives alone"],
        "ai_reasoning": "A missed medication refill combined with living alone raises a moderate follow-up risk.",
        "status": "Pending Review",
        "raw_text": "Mdm Wong at Blk 88 Toa Payoh Lor 4 missed her medication refill this month. She lives alone and has no family nearby.",
    },
    {
        "minutes_ago": 1440,
        "reporter_name": "Volunteer (Ad-hoc)",
        "resident_name": "Mdm. Ho Lai Fong",
        "address": "Blk 210 Ang Mo Kio Ave 3 #07-22",
        "urgency_score": 3,
        "concerns": ["Needs help with groceries"],
        "ai_reasoning": "A routine support request with no urgent welfare signals.",
        "status": "Assigned",
        "raw_text": "Mdm Ho at Blk 210 Ang Mo Kio Ave 3 needs help buying groceries this week.",
    },
    {
        "minutes_ago": 4320,
        "reporter_name": "Care Corner",
        "resident_name": "Mr. Goh Beng Huat",
        "address": "Blk 77 Redhill Close #03-08",
        "urgency_score": 2,
        "concerns": ["Routine check-in"],
        "ai_reasoning": "Routine check-in completed; no active concerns were found.",
        "status": "Resolved",
        "raw_text": "Routine check-in on Mr Goh at Blk 77 Redhill Close. He is well and has groceries.",
    },
    {
        "minutes_ago": 5000,
        "reporter_name": "Police Community Post",
        "resident_name": "Mdm. Aisha Rahman",
        "address": "Blk 24 Eunos Cres #09-14",
        "urgency_score": 6,
        "concerns": ["Hospital discharge", "Lives alone"],
        "ai_reasoning": "Discharged from hospital this week and living alone; needed follow-up within 48 hours.",
        "status": "Resolved",
        "raw_text": "Mdm Aisha at Blk 24 Eunos Cres was discharged from hospital and lives alone. Please follow up.",
    },
]


def seed_demo_data():
    if Report.query.count() > 0:
        return
    now = utcnow()
    for row in DEMO_REPORTS:
        db.session.add(
            Report(
                reporter_name=row["reporter_name"],
                raw_text=row["raw_text"],
                resident_name=row["resident_name"],
                address=row["address"],
                concerns=row["concerns"],
                urgency_score=row["urgency_score"],
                ai_reasoning=row["ai_reasoning"],
                status=row["status"],
                created_at=now - timedelta(minutes=row["minutes_ago"]),
            )
        )
    db.session.commit()
