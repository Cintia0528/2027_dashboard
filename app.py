import streamlit as st
import sqlite3
import json
import calendar
from datetime import date, timedelta
from pathlib import Path
import pandas as pd

APP_DIR = Path(__file__).parent
DB_PATH = APP_DIR / "2027_dashboard.db"

st.set_page_config(page_title="2027 Personal Dashboard", page_icon="📅", layout="wide")

def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS kv (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )""")
    conn.commit()
    return conn

def load(key, default):
    with db() as conn:
        row = conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    if not row:
        return default
    try:
        return json.loads(row[0])
    except Exception:
        return default

def save(key, value):
    with db() as conn:
        conn.execute(
            "INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value, ensure_ascii=False, default=str))
        )
        conn.commit()

def df_load(key, columns):
    rows = load(key, [])
    return pd.DataFrame(rows, columns=columns) if rows else pd.DataFrame(columns=columns)

def save_df(key, frame):
    clean = frame.copy().where(pd.notnull(frame), None)
    save(key, clean.to_dict(orient="records"))

def init(key, default):
    if key not in st.session_state:
        st.session_state[key] = load(key, default)

def persist_editor(key, frame):
    save_df(key, frame)

def sort_reading_list(frame):
    return frame.sort_values(
        ["Category", "Book title"],
        key=lambda column: column.fillna("").astype(str).str.casefold(),
        kind="stable",
    ).reset_index(drop=True)

st.title("2027 Personal Dashboard")

pages = [
    "Weekly Overview", "Personal development", "Finances", "Reading",
    "Digital detox & hobbies", "Runs & races", "Nutrition", "Languages"
]
page = st.sidebar.radio("Modules", pages)
st.sidebar.divider()
st.sidebar.caption("Local data file: `2027_dashboard.db`")

if page == "Weekly Overview":
    st.header("Weekly Overview")
    st.caption(
        "Plan activities in 30-minute blocks from 06:00 to 22:00. "
        "Suggested activities: Lift, Run, Cooking, Chores, Spanish, Work, Meals. "
        "You can enter any text."
    )

    weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    saved_dates = load("weekly_overview_dates", [])
    try:
        default_dates = [date.fromisoformat(value) for value in saved_dates]
        if len(default_dates) != 7:
            raise ValueError("Expected seven dates")
    except (TypeError, ValueError):
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        default_dates = [monday + timedelta(days=offset) for offset in range(7)]

    date_columns = st.columns(7)
    selected_dates = []
    for index, (column, weekday) in enumerate(zip(date_columns, weekdays)):
        with column:
            st.caption(weekday)
            selected_dates.append(
                st.date_input(
                    "Date",
                    value=default_dates[index],
                    key=f"weekly_overview_date_{index}",
                    label_visibility="collapsed",
                )
            )

    if len(set(selected_dates)) != len(selected_dates):
        st.warning("Choose a different date for each day of the week.")

    time_slots = [
        f"{hour:02d}:{minute:02d}"
        for hour in range(6, 22)
        for minute in (0, 30)
    ]
    schedule = load("weekly_overview_schedule", {})
    plan = {"Time": time_slots}
    for weekday, selected_date in zip(weekdays, selected_dates):
        day_plan = schedule.get(selected_date.isoformat(), {})
        plan[weekday] = [day_plan.get(slot, "") for slot in time_slots]

    editor_key = "weekly_overview_plan_" + "_".join(
        selected_date.isoformat() for selected_date in selected_dates
    )
    edited_plan = st.data_editor(
        pd.DataFrame(plan),
        column_config={
            weekday: st.column_config.TextColumn(
                help="Enter any activity. Suggested: Lift, Run, Cooking, Chores, Spanish, Work, Meals.",
            )
            for weekday in weekdays
        },
        disabled=["Time"],
        hide_index=True,
        num_rows="fixed",
        use_container_width=True,
        height=800,
        key=editor_key,
    )

    if st.button("Save weekly plan", key="save_weekly_overview"):
        if len(set(selected_dates)) != len(selected_dates):
            st.error("Choose a different date for each day before saving.")
        else:
            schedule = load("weekly_overview_schedule", {})
            for weekday, selected_date in zip(weekdays, selected_dates):
                schedule[selected_date.isoformat()] = {
                    slot: activity.strip()
                    for slot, activity in zip(time_slots, edited_plan[weekday])
                    if isinstance(activity, str) and activity.strip()
                }
            save("weekly_overview_dates", [selected_date.isoformat() for selected_date in selected_dates])
            save("weekly_overview_schedule", schedule)
            st.success("Weekly plan saved.")

elif page == "Personal development":
    st.header("Personal development")
    year = 2027
    completed = set(load("personal_days", []))
    months = st.columns(3)
    for mi, month in enumerate(range(1, 13)):
        with months[mi % 3]:
            with st.container(border=True):
                st.subheader(calendar.month_name[month])
                weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
                cols = st.columns(7)
                for c, wd in zip(cols, weekdays):
                    c.caption(wd)
                weeks = calendar.monthcalendar(year, month)
                for week in weeks:
                    cols = st.columns(7)
                    for col, day in zip(cols, week):
                        if day == 0:
                            col.write(" ")
                        else:
                            iso = date(year, month, day).isoformat()
                            checked = iso in completed
                            col.markdown(f"**{day}**")
                            new = col.checkbox(
                                str(day),
                                value=checked,
                                key=f"pd_{iso}",
                                label_visibility="collapsed",
                            )
                            if new:
                                completed.add(iso)
                            else:
                                completed.discard(iso)
    save("personal_days", sorted(completed))
    st.divider()
    st.subheader("Resources")
    resources = df_load("personal_resources", ["Resource", "Type", "Status", "Notes"])
    edited = st.data_editor(resources, num_rows="dynamic", use_container_width=True, key="pd_resources",
                            column_config={
                                "Type": st.column_config.SelectboxColumn(options=["Book", "Workbook", "Activity", "Video", "Article", "Other"]),
                                "Status": st.column_config.SelectboxColumn(options=["To do", "In progress", "Completed"])
                            })
    if st.button("Save resources", key="save_pd_resources"):
        persist_editor("personal_resources", edited)
        st.success("Resources saved.")

elif page == "Finances":
    st.header("Finances")
    month_names = list(calendar.month_name)[1:]
    selected_month = st.selectbox("Month", month_names, index=0, key="finance_month")
    month_idx = month_names.index(selected_month) + 1
    key_suffix = f"2027-{month_idx:02d}"
    st.subheader(f"{selected_month} 2027")
    left, right = st.columns(2)
    with left:
        st.markdown("#### Income")
        income = df_load(f"income_{key_suffix}", ["Name", "Amount"])
        income_edit = st.data_editor(income, num_rows="dynamic", use_container_width=True, key=f"income_editor_{key_suffix}",
                                     column_config={"Amount": st.column_config.NumberColumn(format="%.2f", min_value=0)})
        if st.button("Save income", key=f"save_income_{key_suffix}"):
            persist_editor(f"income_{key_suffix}", income_edit)
            st.success("Income saved.")
    with right:
        st.markdown("#### Expenses")

        st.markdown("**Monthly fixed**")
        fixed_key = f"fixed_{key_suffix}"
        fixed_default = [{"Expense": x, "Amount": None} for x in ["Rent", "Utilities", "Subscriptions"]]
        fixed = df_load(fixed_key, ["Expense", "Amount"])

        if fixed.empty:
            fixed = pd.DataFrame(fixed_default)

        fixed_edit_monthly = st.data_editor(
            fixed,
            num_rows="dynamic",
            use_container_width=True,
            key=f"fixed_editor_monthly_{key_suffix}",
            column_config={"Amount": st.column_config.NumberColumn(format="%.2f", min_value=0)}
        )

        st.markdown("**Monthly variable**")
        variable_key = f"variable_{key_suffix}"
        variable = df_load(variable_key, ["Expense", "Amount"])

        variable_edit_monthly = st.data_editor(
            variable,
            num_rows="dynamic",
            use_container_width=True,
            key=f"variable_editor_monthly_{key_suffix}",
            column_config={"Amount": st.column_config.NumberColumn(format="%.2f", min_value=0)}
        )

        st.markdown("**Six-month fixed expenses**")
        six_month_key = f"six_month_fixed_{key_suffix}"
        six_month = df_load(six_month_key, ["Expense", "Amount"])

        six_month_edit = st.data_editor(
            six_month,
            num_rows="dynamic",
            use_container_width=True,
            key=f"six_month_editor_{key_suffix}",
            column_config={"Amount": st.column_config.NumberColumn(format="%.2f", min_value=0)}
        )

        if st.button("Save expenses", key=f"save_expenses_{key_suffix}"):
            persist_editor(fixed_key, fixed_edit_monthly)
            persist_editor(variable_key, variable_edit_monthly)
            persist_editor(six_month_key, six_month_edit)
            st.success("Expenses saved.")

elif page == "Reading":
    st.header("Reading list")
    books = sort_reading_list(df_load("books", ["Book title","Category", "Read"]))
    edited = st.data_editor(books, num_rows="dynamic", use_container_width=True, key="books_editor",
                            column_config={"Read": st.column_config.CheckboxColumn()
                            })
    if st.button("Save reading list"):
        persist_editor("books", sort_reading_list(edited))
        st.success("Reading list saved.")

elif page == "Digital detox & hobbies":
    st.header("Digital detox & hobbies")
    hobbies = df_load("hobbies", ["Hobby / activity", "Estimated budget", "Comments"])
    edited = st.data_editor(hobbies, num_rows="dynamic", use_container_width=True, key="hobbies_editor",
                            column_config={"Estimated budget": st.column_config.TextColumn(help="Enter an amount and currency, e.g. 8,000 HUF or 20 EUR.")})
    if st.button("Save hobbies"):
        persist_editor("hobbies", edited)
        st.success("Hobbies saved.")

elif page == "Runs & races":
    st.header("Runs & races")
    races = df_load("races", ["Month", "Event", "Date", "Type", "Link", "Cost", "Comment", "Location", "Paid", "Done"])
    edited = st.data_editor(races, num_rows="dynamic", use_container_width=True, key="races_editor",
                            column_config={
                                "Month": st.column_config.SelectboxColumn(options=list(calendar.month_name)[1:]),
                                "Type": st.column_config.SelectboxColumn(options=["Running", "OCR", "Hike", "Other"]),
                                "Link": st.column_config.LinkColumn(),
                                "Cost": st.column_config.TextColumn(help="Keep the original currency, e.g. 85 EUR or 8,000 HUF."),
                                "Paid": st.column_config.CheckboxColumn(),
                                "Done": st.column_config.CheckboxColumn()
                            })
    if st.button("Save races"):
        persist_editor("races", edited)
        st.success("Race calendar saved.")
    st.divider()
    st.subheader("Athletic goals")
    goals = df_load("race_goals", ["Goal", "Achieved"])
    goals_edit = st.data_editor(goals, num_rows="dynamic", use_container_width=True, key="goals_editor",
                                column_config={"Achieved": st.column_config.CheckboxColumn()})
    if st.button("Save goals"):
        persist_editor("race_goals", goals_edit)
        st.success("Goals saved.")

elif page == "Nutrition":
    st.header("Nutrition")
    st.subheader("2027 guidelines")
    guidelines = [
        "Protein-focused: Meat, fish, eggs and other whole-food protein sources.",
        "Relatively low-carb: No need for keto or strict carnivore, but avoid making carbohydrate-heavy foods the foundation of meals.",
        "No dairy.",
        "More variety: Include vegetables, fruit, nuts and different protein sources.",
        "Whole foods: Avoid recreating desserts, pancakes and junk food using supposedly acceptable ingredients.",
        "No crash diets: Eat to support muscle growth, running performance and recovery.",
        "No scale obsession: Focus on consistency, performance and body composition."
    ]
    for item in guidelines:
        st.markdown(f"- {item}")
    st.divider()
    st.subheader("Meal schedule")
    meal_data = [
        ("09:00", "Breakfast / post-workout"),
        ("12:00", "Lunch"),
        ("15:00", "Afternoon meal"),
        ("18:00", "Dinner"),
        ("21:00", "Evening meal")
    ]
    st.table(pd.DataFrame(meal_data, columns=["Time", "Meal"]))
    st.divider()
    st.subheader("Food structure & seasonal calendar")
    seasons = {
        "Spring": {
            "Vegetables": "Asparagus, radishes, spinach, lettuce, spring onions, sorrel, kohlrabi.",
            "Fruit": "Rhubarb, early strawberries.",
            "Nuts & seeds": "Walnuts, hazelnuts (stored); pumpkin and sunflower seeds.",
        },
        "Summer": {
            "Vegetables": "Tomatoes, peppers, zucchini, cucumber, eggplant, green beans.",
            "Fruit": "Cherries, sour cherries, apricots, peaches, plums, raspberries, blueberries, melons.",
            "Nuts & seeds": "Walnuts and hazelnuts (stored); pumpkin and sunflower seeds.",
        },
        "Autumn": {
            "Vegetables": "Pumpkin, beetroot, carrots, cabbage, cauliflower, broccoli, mushrooms.",
            "Fruit": "Grapes, apples, pears, quinces, plums.",
            "Nuts & seeds": "Fresh walnuts, hazelnuts, pumpkin seeds.",
        },
        "Winter": {
            "Vegetables": "Carrots, parsley root, parsnips, cabbage, beetroot, onions, stored pumpkin.",
            "Fruit": "Stored apples and pears; imported citrus and kiwi.",
            "Nuts & seeds": "Walnuts, hazelnuts, almonds (stored); pumpkin and sunflower seeds.",
        }
    }
    season = st.radio("Season", list(seasons), horizontal=True)
    for category, foods in seasons[season].items():
        st.markdown(f"**{category}**")
        st.write(foods)
    st.markdown("**Year-round protein**")
    st.write("Beef, chicken, turkey, pork, fish, seafood and eggs.")
    st.markdown("**Year-round fats**")
    st.write("Olive oil, avocado, olives, nuts and seeds.")
    st.divider()
    st.subheader("My seasonal food additions")
    seasonal_custom = df_load("seasonal_custom", ["Season", "Category", "Food", "Notes"])
    custom_edit = st.data_editor(seasonal_custom, num_rows="dynamic", use_container_width=True, key="seasonal_custom_editor",
                                 column_config={
                                     "Season": st.column_config.SelectboxColumn(options=["Spring", "Summer", "Autumn", "Winter", "Year-round"]),
                                     "Category": st.column_config.SelectboxColumn(options=["Vegetables", "Fruit", "Nuts & seeds", "Protein", "Fats", "Other"])
                                 })
    if st.button("Save seasonal additions"):
        persist_editor("seasonal_custom", custom_edit)
        st.success("Seasonal food additions saved.")

elif page == "Languages":
    st.header("Languages")
    st.subheader("Spanish")
    st.markdown("**Target:** B1 → B2 → C1  \n**Planned commitment:** 90 minutes daily")
    st.markdown("**Resources**")
    spanish_resources = df_load("spanish_resources", ["Resource", "Type", "Status", "Notes"])
    if spanish_resources.empty:
        spanish_resources = pd.DataFrame([
            {"Resource": "Colores A2–B1 textbook", "Type": "Textbook", "Status": "In progress", "Notes": "Finish this first."},
            {"Resource": "Colores A2–B1 exercises", "Type": "Exercises", "Status": "In progress", "Notes": ""},
            {"Resource": "Colores B2", "Type": "Textbook", "Status": "To do", "Notes": ""},
            {"Resource": "Spanish books", "Type": "Reading", "Status": "To do", "Notes": ""},
            {"Resource": "Movies / series", "Type": "Listening", "Status": "To do", "Notes": ""},
            {"Resource": "Words and expressions", "Type": "Vocabulary", "Status": "Ongoing", "Notes": ""}
        ])
    sr_edit = st.data_editor(spanish_resources, num_rows="dynamic", use_container_width=True, key="spanish_resources_editor",
                             column_config={
                                 "Type": st.column_config.SelectboxColumn(options=["Textbook", "Exercises", "Listening", "Reading", "Speaking", "Writing", "Vocabulary", "Other"]),
                                 "Status": st.column_config.SelectboxColumn(options=["To do", "In progress", "Ongoing", "Completed"])
                             })
    if st.button("Save Spanish resources"):
        persist_editor("spanish_resources", sr_edit)
        st.success("Spanish resources saved.")
    st.markdown("**Weekly activity plan — 90 minutes per day**")
    spanish_plan = [
        ("Monday", "Grammar / Colores (45m); listening (30m); vocabulary (15m)"),
        ("Tuesday", "Speaking (45m); reading (30m); vocabulary (15m)"),
        ("Wednesday", "Grammar / Colores (45m); listening (30m); vocabulary (15m)"),
        ("Thursday", "Writing (30m); speaking (45m); vocabulary (15m)"),
        ("Friday", "Listening (45m); reading (30m); vocabulary (15m)"),
        ("Saturday", "Speaking (45m); grammar / Colores (30m); vocabulary (15m)"),
        ("Sunday", "Reading (30m); writing (30m); listening (15m); review (15m)")
    ]
    plan_df = pd.DataFrame([{"Day": d, "Plan": p, "Done": False} for d,p in spanish_plan])
    spanish_checks = df_load("spanish_weekly_checks", ["Day", "Plan", "Done"])
    if spanish_checks.empty:
        spanish_checks = plan_df
    sp_edit = st.data_editor(spanish_checks, use_container_width=True, key="spanish_plan_editor",
                             column_config={"Done": st.column_config.CheckboxColumn()})
    if st.button("Save Spanish weekly checklist"):
        persist_editor("spanish_weekly_checks", sp_edit)
        st.success("Spanish weekly checklist saved.")
    st.divider()
    st.subheader("French")
    st.markdown("**Status:** Upcoming  \n**Planned commitment:** 90min daily  \n**Approach:** Reuse the four-skill method: listening, reading, speaking and writing. Activate when French becomes your primary language project.")
    french = df_load("french_resources", ["Resource", "Type", "Status", "Notes"])
    fr_edit = st.data_editor(french, num_rows="dynamic", use_container_width=True, key="french_resources_editor",
                             column_config={
                                 "Type": st.column_config.SelectboxColumn(options=["Textbook", "Exercises", "Listening", "Reading", "Speaking", "Writing", "Vocabulary", "Other"]),
                                 "Status": st.column_config.SelectboxColumn(options=["To do", "In progress", "Ongoing", "Completed"])
                             })
    if st.button("Save French resources"):
        persist_editor("french_resources", fr_edit)
        st.success("French resources saved.")

st.sidebar.divider()
st.sidebar.caption("Tip: use the Save buttons after editing tables. The annual calendar saves automatically.")
