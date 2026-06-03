import calendar
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st


DB_PATH = Path(__file__).with_name("habit_tracker.db")

MONTHS = {
    1: "Januar", 2: "Februar", 3: "Mart", 4: "April",
    5: "Maj", 6: "Jun", 7: "Jul", 8: "Avgust",
    9: "Septembar", 10: "Oktobar", 11: "Novembar", 12: "Decembar",
}


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def run_query(query, params=(), fetch=False):
    conn = connect()
    cur = conn.execute(query, params)
    rows = cur.fetchall() if fetch else None
    conn.commit()
    conn.close()
    return rows


def init_db():
    conn = connect()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS habits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS habit_logs (
            habit_id INTEGER NOT NULL,
            log_date TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (habit_id, log_date),
            FOREIGN KEY (habit_id) REFERENCES habits(id)
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            task_date TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        """
    )

    habit_count = conn.execute("SELECT COUNT(*) AS c FROM habits").fetchone()["c"]
    if habit_count == 0:
        starter_habits = [
            "Popij vodu",
            "Trening / šetnja",
            "Pročitaj 10 strana",
            "Meditacija",
        ]
        conn.executemany(
            "INSERT INTO habits (name, active) VALUES (?, 1)",
            [(habit,) for habit in starter_habits],
        )

    conn.commit()
    conn.close()


def get_habits(include_archived=False):
    if include_archived:
        rows = run_query("SELECT id, name, active FROM habits ORDER BY active DESC, id", fetch=True)
    else:
        rows = run_query("SELECT id, name, active FROM habits WHERE active = 1 ORDER BY id", fetch=True)
    return [dict(row) for row in rows]


def add_habit(name):
    clean_name = name.strip()
    if not clean_name:
        return
    run_query(
        "INSERT OR IGNORE INTO habits (name, active) VALUES (?, 1)",
        (clean_name,),
    )


def archive_habit(habit_id):
    run_query("UPDATE habits SET active = 0 WHERE id = ?", (habit_id,))


def reactivate_habit(habit_id):
    run_query("UPDATE habits SET active = 1 WHERE id = ?", (habit_id,))


def set_habit_done(habit_id, day_value, done):
    day_text = day_value.isoformat() if isinstance(day_value, date) else str(day_value)
    if done:
        run_query(
            """
            INSERT OR REPLACE INTO habit_logs (habit_id, log_date, done)
            VALUES (?, ?, 1)
            """,
            (habit_id, day_text),
        )
    else:
        run_query(
            "DELETE FROM habit_logs WHERE habit_id = ? AND log_date = ?",
            (habit_id, day_text),
        )


def get_log_map(start_day, end_day):
    rows = run_query(
        """
        SELECT habit_id, log_date, done
        FROM habit_logs
        WHERE log_date BETWEEN ? AND ?
        """,
        (start_day.isoformat(), end_day.isoformat()),
        fetch=True,
    )
    return {(row["habit_id"], row["log_date"]): bool(row["done"]) for row in rows}


def add_task(title, task_day):
    clean_title = title.strip()
    if not clean_title:
        return
    run_query(
        """
        INSERT INTO tasks (title, task_date, done, created_at)
        VALUES (?, ?, 0, ?)
        """,
        (clean_title, task_day.isoformat(), datetime.now().isoformat(timespec="seconds")),
    )


def get_tasks(start_day, end_day):
    rows = run_query(
        """
        SELECT id, title, task_date, done
        FROM tasks
        WHERE task_date BETWEEN ? AND ?
        ORDER BY task_date, id
        """,
        (start_day.isoformat(), end_day.isoformat()),
        fetch=True,
    )
    return [dict(row) for row in rows]


def set_task_done(task_id, done):
    run_query("UPDATE tasks SET done = ? WHERE id = ?", (int(done), task_id))


def delete_task(task_id):
    run_query("DELETE FROM tasks WHERE id = ?", (task_id,))


def month_bounds(year, month):
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def format_date(day_value):
    if isinstance(day_value, str):
        day_value = date.fromisoformat(day_value)
    return day_value.strftime("%d.%m.%Y")


def build_month_grid(habits, year, month, log_map):
    _, end_day = month_bounds(year, month)
    days_in_month = end_day.day

    rows = []
    for habit in habits:
        row = {"Navika": habit["name"]}
        for day_number in range(1, days_in_month + 1):
            day_text = date(year, month, day_number).isoformat()
            row[str(day_number)] = log_map.get((habit["id"], day_text), False)
        rows.append(row)

    return pd.DataFrame(rows)


def build_habit_stats(habits, year, month, log_map):
    start_day, end_day = month_bounds(year, month)
    days_in_month = end_day.day

    habit_rows = []
    day_rows = []

    for habit in habits:
        done_count = 0
        for day_number in range(1, days_in_month + 1):
            day_text = date(year, month, day_number).isoformat()
            done_count += int(log_map.get((habit["id"], day_text), False))

        percent = (done_count / days_in_month * 100) if days_in_month else 0
        habit_rows.append(
            {
                "Navika": habit["name"],
                "Urađeno": done_count,
                "Moguće": days_in_month,
                "Procenat": round(percent, 1),
            }
        )

    for day_number in range(1, days_in_month + 1):
        day_text = date(year, month, day_number).isoformat()
        done_that_day = sum(
            int(log_map.get((habit["id"], day_text), False))
            for habit in habits
        )
        day_rows.append({"Dan": day_number, "Urađeno": done_that_day})

    return pd.DataFrame(habit_rows), pd.DataFrame(day_rows)


def render_day_panel(title, day_value, habits):
    st.subheader(f"{title} · {format_date(day_value)}")

    log_map = get_log_map(day_value, day_value)

    st.markdown("**Svakodnevne navike**")
    if not habits:
        st.info("Dodaj prvu naviku u tabu Podešavanja.")
    else:
        for habit in habits:
            old_value = log_map.get((habit["id"], day_value.isoformat()), False)
            key = f"habit_{title}_{habit['id']}_{day_value.isoformat()}"
            new_value = st.checkbox(habit["name"], value=old_value, key=key)
            if new_value != old_value:
                set_habit_done(habit["id"], day_value, new_value)
                st.rerun()

    st.markdown("**Posebni zadaci za ovaj dan**")
    with st.form(f"add_task_{title}_{day_value.isoformat()}", clear_on_submit=True):
        new_task = st.text_input("Novi zadatak", placeholder="npr. Završi CV, pozovi majstora...")
        submitted = st.form_submit_button("Dodaj zadatak")
        if submitted and new_task.strip():
            add_task(new_task, day_value)
            st.rerun()

    tasks = get_tasks(day_value, day_value)
    if not tasks:
        st.caption("Nema posebnih zadataka za ovaj datum.")
    else:
        for task in tasks:
            col_task, col_delete = st.columns([0.86, 0.14])
            old_done = bool(task["done"])
            key = f"task_{title}_{task['id']}"
            new_done = col_task.checkbox(task["title"], value=old_done, key=key)
            if new_done != old_done:
                set_task_done(task["id"], new_done)
                st.rerun()

            if col_delete.button("Obriši", key=f"delete_{title}_{task['id']}"):
                delete_task(task["id"])
                st.rerun()


def main():
    st.set_page_config(page_title="Habit Tracker", page_icon="✅", layout="wide")
    init_db()

    st.markdown(
        """
        <style>
        .block-container { padding-top: 1.2rem; max-width: 1500px; }
        .app-title {
            background: linear-gradient(90deg, #063b20, #0f6b35);
            color: white;
            text-align: center;
            padding: 18px;
            border-radius: 10px;
            font-size: 34px;
            font-weight: 800;
            letter-spacing: 0.5px;
            margin-bottom: 16px;
        }
        .hint {
            background: #f4f8f5;
            border-left: 5px solid #0f6b35;
            padding: 12px 14px;
            border-radius: 8px;
            margin-bottom: 14px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    today = date.today()

    with st.sidebar:
        st.header("Podešavanje pregleda")
        selected_year = st.number_input("Godina", min_value=2020, max_value=2100, value=today.year, step=1)
        month_names = list(MONTHS.values())
        selected_month_name = st.selectbox(
            "Mesec",
            month_names,
            index=today.month - 1,
        )
        selected_month = month_names.index(selected_month_name) + 1
        st.divider()
        st.caption("Podaci se čuvaju lokalno u fajlu:")
        st.code(str(DB_PATH.name))

    start_day, end_day = month_bounds(int(selected_year), selected_month)
    habits = get_habits()
    log_map = get_log_map(start_day, end_day)
    habit_stats, progress_stats = build_habit_stats(habits, int(selected_year), selected_month, log_map)

    st.markdown(
        f"<div class='app-title'>Habit Tracker · {MONTHS[selected_month]} {int(selected_year)}</div>",
        unsafe_allow_html=True,
    )

    tab_dashboard, tab_plan, tab_month, tab_settings = st.tabs(
        ["DASHBOARD", "DANAS / SUTRA", "MESEČNI PLAN", "PODEŠAVANJA"]
    )

    with tab_dashboard:
        total_done = int(habit_stats["Urađeno"].sum()) if not habit_stats.empty else 0
        total_possible = int(habit_stats["Moguće"].sum()) if not habit_stats.empty else 0
        completion_rate = round(total_done / total_possible * 100, 1) if total_possible else 0

        month_tasks = get_tasks(start_day, end_day)
        task_total = len(month_tasks)
        task_done = sum(int(task["done"]) for task in month_tasks)
        task_rate = round(task_done / task_total * 100, 1) if task_total else 0

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Urađene navike", total_done)
        c2.metric("Uspešnost navika", f"{completion_rate}%")
        c3.metric("Zadaci urađeni", f"{task_done}/{task_total}")
        c4.metric("Uspešnost zadataka", f"{task_rate}%")

        st.progress(completion_rate / 100 if total_possible else 0)

        left_chart, right_chart = st.columns(2)
        with left_chart:
            st.subheader("Mesečni napredak po danima")
            if progress_stats.empty:
                st.info("Nema podataka za grafikon.")
            else:
                st.line_chart(progress_stats.set_index("Dan"))

        with right_chart:
            st.subheader("Poređenje navika")
            if habit_stats.empty:
                st.info("Dodaj navike da vidiš statistiku.")
            else:
                st.bar_chart(habit_stats.set_index("Navika")[["Urađeno"]])

        st.subheader("Tabela uspešnosti")
        if habit_stats.empty:
            st.info("Još nema aktivnih navika.")
        else:
            show_stats = habit_stats.copy()
            show_stats["Procenat"] = show_stats["Procenat"].astype(str) + "%"
            st.dataframe(show_stats, hide_index=True, use_container_width=True)

    with tab_plan:
        st.markdown(
            "<div class='hint'>Ovde pratiš današnje obaveze i unapred pripremaš sutrašnji dan.</div>",
            unsafe_allow_html=True,
        )
        col_today, col_tomorrow = st.columns(2)
        with col_today:
            render_day_panel("Danas", today, habits)
        with col_tomorrow:
            render_day_panel("Sutra", today + timedelta(days=1), habits)

    with tab_month:
        st.subheader("Svakodnevne navike kroz ceo mesec")
        st.caption("Klikni u kućicu da označiš da je navika urađena tog dana. Promene se čuvaju automatski.")

        if not habits:
            st.info("Nema aktivnih navika. Dodaj ih u tabu Podešavanja.")
        else:
            original_grid = build_month_grid(habits, int(selected_year), selected_month, log_map)
            days_in_month = end_day.day

            column_config = {
                str(day_number): st.column_config.CheckboxColumn(str(day_number), default=False)
                for day_number in range(1, days_in_month + 1)
            }

            edited_grid = st.data_editor(
                original_grid,
                hide_index=True,
                use_container_width=True,
                disabled=["Navika"],
                column_config=column_config,
                num_rows="fixed",
                key=f"month_grid_{int(selected_year)}_{selected_month}_{len(habits)}_{sum(h['id'] for h in habits)}",
            )

            changed_cells = 0
            for row_index, habit in enumerate(habits):
                for day_number in range(1, days_in_month + 1):
                    column_name = str(day_number)
                    old_value = bool(original_grid.at[row_index, column_name])
                    new_value = bool(edited_grid.at[row_index, column_name])
                    if old_value != new_value:
                        set_habit_done(
                            habit["id"],
                            date(int(selected_year), selected_month, day_number),
                            new_value,
                        )
                        changed_cells += 1

            if changed_cells:
                st.success(f"Sačuvano izmena: {changed_cells}")
                st.rerun()

        st.divider()
        st.subheader("Posebni zadaci za izabrani mesec")

        default_task_day = today
        if not (start_day <= default_task_day <= end_day):
            default_task_day = start_day

        with st.form("add_month_task", clear_on_submit=True):
            c_date, c_title = st.columns([0.25, 0.75])
            task_day = c_date.date_input(
                "Datum",
                value=default_task_day,
                min_value=start_day,
                max_value=end_day,
            )
            task_title = c_title.text_input("Zadatak", placeholder="npr. Plati račun, zakaži pregled...")
            submitted = st.form_submit_button("Dodaj u mesečni plan")
            if submitted and task_title.strip():
                add_task(task_title, task_day)
                st.rerun()

        month_tasks = get_tasks(start_day, end_day)
        if not month_tasks:
            st.caption("Nema posebnih zadataka za ovaj mesec.")
        else:
            current_date_text = None
            for task in month_tasks:
                if task["task_date"] != current_date_text:
                    current_date_text = task["task_date"]
                    st.markdown(f"**{format_date(current_date_text)}**")

                col_task, col_delete = st.columns([0.88, 0.12])
                old_done = bool(task["done"])
                key = f"month_task_{task['id']}"
                new_done = col_task.checkbox(task["title"], value=old_done, key=key)
                if new_done != old_done:
                    set_task_done(task["id"], new_done)
                    st.rerun()

                if col_delete.button("Obriši", key=f"month_delete_{task['id']}"):
                    delete_task(task["id"])
                    st.rerun()

    with tab_settings:
        st.subheader("Dodaj novu svakodnevnu naviku")
        with st.form("add_habit_form", clear_on_submit=True):
            habit_name = st.text_input("Naziv navike", placeholder="npr. Učenje engleskog 20 minuta")
            submitted = st.form_submit_button("Dodaj naviku")
            if submitted and habit_name.strip():
                add_habit(habit_name)
                st.rerun()

        st.divider()
        st.subheader("Aktivne i arhivirane navike")
        all_habits = get_habits(include_archived=True)
        if not all_habits:
            st.info("Još nema navika.")
        else:
            for habit in all_habits:
                col_name, col_action = st.columns([0.75, 0.25])
                status = "aktivna" if habit["active"] else "arhivirana"
                col_name.write(f"**{habit['name']}** · {status}")

                if habit["active"]:
                    if col_action.button("Arhiviraj", key=f"archive_{habit['id']}"):
                        archive_habit(habit["id"])
                        st.rerun()
                else:
                    if col_action.button("Vrati", key=f"reactivate_{habit['id']}"):
                        reactivate_habit(habit["id"])
                        st.rerun()

        st.divider()
        st.subheader("Izvoz statistike")
        if habit_stats.empty:
            st.caption("Nema statistike za izvoz.")
        else:
            csv_data = habit_stats.to_csv(index=False).encode("utf-8")
            st.download_button(
                "Preuzmi CSV za izabrani mesec",
                data=csv_data,
                file_name=f"habit-statistika-{int(selected_year)}-{selected_month:02d}.csv",
                mime="text/csv",
            )

        st.info("Baza podataka je fajl habit_tracker.db u istom folderu kao app.py. Sačuvaj taj fajl kao backup.")


if __name__ == "__main__":
    main()
