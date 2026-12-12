# ---------------------------------------------------------------------------
# Athlete interview video configuration
# ---------------------------------------------------------------------------
# To add a new interview, append a dict to INTERVIEW_VIDEOS:
#   youtube_id  – the 11-character YouTube video ID (from the watch?v= URL)
#   title       – display title for the card
#   athlete_name – full name as it should appear on the page
#   athlete_id  – integer DB athlete_id, or None if not linked to a profile
#   school      – school name string
#   event       – primary event (e.g. "1600 Meters")
#   year        – interview year (int)
#   description – 1-2 sentence blurb shown on the card
# ---------------------------------------------------------------------------

INTERVIEW_VIDEOS = [
    { 
        "youtube_id": "HGQXQSd6kwY",
        "title": "Ellie Barada Interview",
        "athlete_name": "Ellie Barada",
        "athlete_id": 293706,
        "school": "Bloomington South HS",
        "event": "800m",
        "year": 2026,
        "description": "Ellie Barada, an 800m runner at Bloomington South, on how she got into running.",
    },
    { 
        "youtube_id": "jAC3aATeewU ",
        "title": "Kira Smith Interview",
        "athlete_name": "Kira Smith",
        "athlete_id": 302984,
        "school": "Warren Central HS",
        "event": "High Jump",
        "year": 2027,
        "description": "Kira Smith, a high jumper at Warren Central, on how she got into the event.",
    },
    { 
        "youtube_id": "C5RwhfOZcCU",
        "title": "Caleb Winders Interview",
        "athlete_name": "Caleb Winders",
        "athlete_id": 299660,
        "school": "Bloomington North HS",
        "event": "800m",
        "year": 2026,
        "description": "Caleb Winders, an 800m runner at Bloomington North, on how he got into running.",
    },
    { 
        "youtube_id": "e_T8IFLk5OY",
        "title": "Mallory Weller Interview",
        "athlete_name": "Mallory Weller",
        "athlete_id": 291895,
        "school": "Ft. Wayne Concordia Lutheran HS",
        "event": "Distance",
        "year": 2026,
        "description": "Mallory Weller, a distance runner at Fort Wayne Concordia Lutheran, on how she got into running.",
    },

        { 
        "youtube_id": "Rxy_l8pqRZo ",
        "title": "Noah Bontrager Interview",
        "athlete_name": "Noah Bontrager",
        "athlete_id": 297373,
        "school": "Westview HS",
        "event": "Distance",
        "year": 2026,
        "description": "Westview distance runner Noah Bontrager on training, racing and his goals."
    },
]
