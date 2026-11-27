import random
from datetime import datetime, timedelta
import pandas as pd

topics = {
    "Technical": [
        "The Wi-Fi in room 402 was completely dead. Couldn't work.",
        "The smart TV in the room wouldn't connect to the network.",
        "Air conditioning broke down in the middle of the night. No sleep.",
        "The keycard reader on our door kept failing. Had to walk to reception 3 times.",
    ],
    "Billing": [
        "I was charged twice for the minibar. Please refund.",
        "The booking site said breakfast was included, but reception charged us €20.",
        "Hidden resort fee at checkout that wasn't mentioned online.",
        "Charged for a late checkout that we never requested.",
    ],
    "Logistics": [
        "Room service took 2 hours to arrive. Food was cold.",
        "Our luggage was lost by the bellboy for 3 hours.",
        "The airport shuttle never showed up. Had to pay for a taxi.",
        "Housekeeping didn't clean our room until 5 PM.",
    ],
    "Facilities": [
        "The pool was closed for maintenance during our entire stay.",
        "The gym equipment was outdated and broken.",
        "The elevator was out of order and we are on the 10th floor.",
        "The walls are paper thin. Could hear the neighbors all night.",
    ],
    "General Praise": [
        "Beautiful hotel, amazing staff, perfect location!",
        "The spa was incredible. Best massage I've ever had.",
        "The breakfast buffet was delicious with so many options.",
        "The view from the rooftop bar is stunning. Will be back!",
    ],
}

names = [
    "Alice", "Bob", "Charlie", "Diana", "Evan", "Fiona", "George", "Hannah",
    "Ian", "Julia", "Kevin", "Laura", "Mike", "Nina", "Oscar", "Paula",
    "Quinn", "Rachel", "Steve", "Tina",
]

data = []
end_date = datetime(2026, 11, 26)
start_date = end_date - timedelta(days=89)

for i in range(1, 101):
    category = random.choice(list(topics.keys()))
    text = random.choice(topics[category])
    name = random.choice(names)
    date = start_date + timedelta(days=random.randint(0, 90))

    if random.random() > 0.7:
        text = text.upper() if random.random() > 0.5 else text.lower()

    data.append({
        "review_id": f"REV-{i:03d}",
        "customer_name": name,
        "date": date.strftime("%Y-%m-%d"),
        "rating": 1 if category != "General Praise" else 5,
        "review_text": text,
    })

df = pd.DataFrame(data)
df.to_csv("hotel_reviews.csv", index=False)
print("✅ 100 hotel reviews generated and saved to hotel_reviews.csv")
