import os
import re
import pandas as pd
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import date


class DataProcessor:
    def __init__(self):
        self.data = []
        self.errors = []

    def clean_phone(self, val):
        if pd.isna(val):
            return None
        digits = re.sub(r'\D', '', str(val))
        if len(digits) == 11 and digits[0] == '8':
            digits = '7' + digits[1:]
        if len(digits) == 11 and digits[0] == '7' and digits[1] == '9':
            return "+7 ({}) {}-{}-{}".format(digits[1:4], digits[4:7], digits[7:9], digits[9:11])
        self.errors.append(("Телефон", "Некорректный формат: {}".format(val)))
        return None

    def detect_gender(self, fio):
        if pd.isna(fio):
            return "Не указан"
        parts = fio.strip().split()
        if len(parts) >= 3:
            patr = parts[2].lower()
            if patr.endswith(('вна', 'чна', 'шна', 'овна', 'евна', 'ична', 'кызы', 'ова')):
                return "Ж"
            if patr.endswith(('вич', 'тич', 'мич', 'ович', 'евич', 'ич', 'оглы', 'уулу', 'ов')):
                return "М"
        if len(parts) >= 2:
            name = parts[1].lower()
            male_exceptions = ['никита', 'илья', 'фома', 'кузьма', 'савва', 'лука']
            if name.endswith(('а', 'я')) and name not in male_exceptions:
                return "Ж"
            if name.endswith(('й', 'н', 'р', 'д', 'м', 'к', 'л', 'ш', 'щ', 'х', 'г', 'б', 'в', 'ж', 'з')):
                return "М"
        if len(parts) >= 1:
            sur = parts[0].lower()
            if sur.endswith(('ова', 'ева', 'ёва', 'ина', 'ына', 'ская', 'цкая', 'ая', 'яя')):
                return "Ж"
            if sur.endswith(('ов', 'ев', 'ёв', 'ин', 'ын', 'ский', 'цкий', 'ой', 'ый')):
                return "М"
        return "Не указан"

    def calc_age_group(self, dob):
        if pd.isna(dob):
            self.errors.append(("Дата рождения", "Дата не указана"))
            return "Нет данных"
        try:
            parsed = pd.to_datetime(dob, dayfirst=False, errors='coerce')
            if pd.isna(parsed):
                self.errors.append(("Дата рождения", "Ошибка парсинга: {}".format(dob)))
                return "Нет данных"
            today = date.today()
            age = today.year - parsed.year - ((today.month, today.day) < (parsed.month, parsed.day))
            if age < 0 or age > 120:
                self.errors.append(("Дата рождения", "Некорректный возраст: {}".format(age)))
                return "Нет данных"
            decade = (age // 10) * 10
            return "{}-{}".format(decade, decade + 9)
        except Exception:
            self.errors.append(("Дата рождения", "Ошибка парсинга: {}".format(dob)))
            return "Нет данных"

    def is_family(self, fio, phones_count):
        if phones_count > 1:
            return True
        if pd.isna(fio):
            return False
        return ' и ' in fio.lower()

    def link_messages(self, raw_phones, fio, messages_df):
        found = []
        phones_clean = [re.sub(r'\D', '', str(p)) for p in raw_phones if not pd.isna(p)]
        surname = fio.split()[0].lower() if pd.notna(fio) and fio.split() else ""
        for _, msg_row in messages_df.iterrows():
            msg_text = str(msg_row.iloc[0])
            msg_low = msg_text.lower()
            matched = False
            for p in phones_clean:
                if p in re.sub(r'\D', '', msg_text):
                    matched = True
                    break
            if not matched and surname and len(surname) > 3:
                if surname in msg_low:
                    matched = True
            if matched:
                found.append(msg_text[:100] + "...")
        return " | ".join(list(set(found))) if found else "Нет обращений"

    def detect_file_type(self, file_path):
        try:
            df = pd.read_excel(file_path, nrows=5)
            cols = [str(c).strip().lower() for c in df.columns]
            if 'фио' in cols and 'id' in cols:
                return 'fio'
            elif 'номер телефона' in cols and 'id' in cols:
                return 'phone'
            elif len(cols) == 1 or (len(cols) <= 3 and 'id' not in cols):
                return 'messages'
            else:
                return 'unknown'
        except Exception:
            return 'unknown'

    def load_and_process(self, fio_path, phone_path, msg_path):
        self.data = []
        self.errors = []

        df_fio = pd.read_excel(fio_path)
        df_phone = pd.read_excel(phone_path)
        df_msg = pd.read_excel(msg_path, header=None)

        df_fio = df_fio.dropna(subset=['ФИО'])
        df_fio = df_fio[df_fio['ФИО'].astype(str).str.strip() != '']
        df_fio = df_fio.drop_duplicates(subset=['ID'], keep='first')

        phones_grouped = df_phone.groupby('ID')['Номер телефона'].apply(list).to_dict()

        for _, row in df_fio.iterrows():
            sid = row['ID']
            fio = str(row['ФИО']).strip()
            raw_phones = phones_grouped.get(sid, [])

            valid_phones = []
            for p in raw_phones:
                clean_p = self.clean_phone(p)
                if clean_p:
                    valid_phones.append(clean_p)

            if valid_phones:
                phone_str = ", ".join(valid_phones)
            else:
                phone_str = "Нет номера"
                if not raw_phones:
                    self.errors.append((fio, "Телефон", "Отсутствует номер"))

            is_family = self.is_family(fio, len(raw_phones))
            detected_gender = self.detect_gender(fio)
            original_gender = str(row.get('Пол', '')).strip().upper()
            if original_gender not in ['М', 'Ж']:
                original_gender = ""

            if is_family:
                final_gender = "—"
            else:
                final_gender = detected_gender if detected_gender != "Не указан" else original_gender
                if original_gender and detected_gender != "Не указан" and original_gender != detected_gender:
                    self.errors.append((fio, "Пол",
                                        "Расхождение: в файле '{}', по ФИО '{}'".format(original_gender, detected_gender)))
                elif not original_gender and detected_gender != "Не указан":
                    self.errors.append((fio, "Пол",
                                        "Не был указан, определён по ФИО как '{}'".format(detected_gender)))
                elif detected_gender == "Не указан" and not original_gender:
                    self.errors.append((fio, "Пол", "Не удалось определить"))

            age_group = self.calc_age_group(row.get('Дата рождения'))

            if is_family:
                category = "Семейные аккаунты"
            elif final_gender == "М":
                category = "Мужчины"
            elif final_gender == "Ж":
                category = "Женщины"
            else:
                category = "Не указано"

            comments = self.link_messages(raw_phones, fio, df_msg)

            self.data.append({
                "ID": sid,
                "ФИО": fio,
                "Пол": final_gender,
                "Возрастная группа": age_group,
                "Категория": category,
                "Телефон": phone_str,
                "Комментарий": comments
            })


class PhonebookApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Единый справочник абонентов")
        self.root.geometry("1100x700")
        self.root.configure(bg="#f0f4f8")

        self._load_icon()

        self.processor = DataProcessor()
        self.file_paths = {'fio': '', 'phone': '', 'messages': ''}

        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.configure_styles()
        self.build_ui()

    def _load_icon(self):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        icon_path = None
        for name in ["phone_icon.png", "phone_icon.gif"]:
            candidate = os.path.join(base_dir, name)
            if os.path.exists(candidate):
                icon_path = candidate
                break
        if not icon_path:
            return
        try:
            photo = tk.PhotoImage(file=icon_path)
            self.root.iconphoto(True, photo)
            self._icon_ref = photo
        except Exception as e:
            print("Ошибка загрузки иконки:", e)

    def configure_styles(self):
        self.style.configure("TNotebook", background="#f0f4f8", borderwidth=0)
        self.style.configure("TNotebook.Tab", padding=[15, 8], font=('Segoe UI', 10, 'bold'),
                             background="#d9e2ec")
        self.style.map("TNotebook.Tab", background=[("selected", "#1e3a8a")],
                       foreground=[("selected", "white")])
        self.style.configure("Treeview", rowheight=25, font=('Segoe UI', 9))
        self.style.configure("Treeview.Heading", font=('Segoe UI', 9, 'bold'), background="#bcccdc")
        self.style.configure("Accent.TButton", font=('Segoe UI', 10, 'bold'),
                             background="#1e3a8a", foreground="white")
        self.style.map("Accent.TButton", background=[("active", "#2c5282")])
        self.style.configure("Ghost.TButton", font=('Segoe UI', 10), background="#e2e8f0")
        self.style.map("Ghost.TButton", background=[("active", "#cbd5e1")])

    def build_ui(self):
        top_frame = tk.Frame(self.root, bg="#1e3a8a", height=60)
        top_frame.pack(fill=tk.X)
        top_frame.pack_propagate(False)

        tk.Label(top_frame, text="СПРАВОЧНИК АБОНЕНТОВ", bg="#1e3a8a", fg="white",
                 font=('Segoe UI', 14, 'bold')).pack(side=tk.LEFT, padx=20, pady=15)

        ttk.Button(top_frame, text="Выгрузить в CSV", style="Ghost.TButton",
                   command=self.export_csv).pack(side=tk.RIGHT, padx=10, pady=15)
        ttk.Button(top_frame, text="Загрузить данные", style="Accent.TButton",
                   command=self.load_files).pack(side=tk.RIGHT, padx=20, pady=15)

        files_frame = tk.Frame(self.root, bg="#f0f4f8")
        files_frame.pack(fill=tk.X, padx=10, pady=(10, 0))

        self.fio_label = tk.Label(files_frame, text="Файл ФИО: не выбран", fg="#999999",
                                  bg="#f0f4f8", font=('Segoe UI', 9))
        self.fio_label.pack(side=tk.LEFT, padx=10)
        ttk.Button(files_frame, text="Обзор...", command=lambda: self.browse_file('fio')).pack(side=tk.LEFT, padx=5)

        self.phone_label = tk.Label(files_frame, text="Файл телефонов: не выбран", fg="#999999",
                                    bg="#f0f4f8", font=('Segoe UI', 9))
        self.phone_label.pack(side=tk.LEFT, padx=10)
        ttk.Button(files_frame, text="Обзор...", command=lambda: self.browse_file('phone')).pack(side=tk.LEFT, padx=5)

        self.msg_label = tk.Label(files_frame, text="Файл сообщений: не выбран", fg="#999999",
                                  bg="#f0f4f8", font=('Segoe UI', 9))
        self.msg_label.pack(side=tk.LEFT, padx=10)
        ttk.Button(files_frame, text="Обзор...", command=lambda: self.browse_file('messages')).pack(side=tk.LEFT, padx=5)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.tab_list = tk.Frame(self.notebook, bg="white")
        self.tab_stats = tk.Frame(self.notebook, bg="white")
        self.tab_errors = tk.Frame(self.notebook, bg="white")

        self.notebook.add(self.tab_list, text="  База абонентов  ")
        self.notebook.add(self.tab_stats, text="  Статистика  ")
        self.notebook.add(self.tab_errors, text="  Журнал ошибок  ")

        self.build_list_tab()
        self.build_stats_tab()
        self.build_errors_tab()

    def build_list_tab(self):
        cols = ("ID", "ФИО", "Пол", "Возрастная группа", "Категория", "Телефон", "Комментарий")
        self.tree = ttk.Treeview(self.tab_list, columns=cols, show="headings")
        for c in cols:
            self.tree.heading(c, text=c)
            if c == "ФИО" or c == "Комментарий":
                self.tree.column(c, width=220)
            elif c == "Телефон":
                self.tree.column(c, width=180)
            else:
                self.tree.column(c, width=120)

        sb = ttk.Scrollbar(self.tab_list, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        sb.pack(side=tk.RIGHT, fill=tk.Y, pady=5)

    def build_stats_tab(self):
        self.stats_text = tk.Text(self.tab_stats, font=('Segoe UI', 11), bg="white", relief=tk.FLAT)
        self.stats_text.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

    def build_errors_tab(self):
        cols = ("Объект", "Поле", "Описание")
        self.err_tree = ttk.Treeview(self.tab_errors, columns=cols, show="headings")
        for c in cols:
            self.err_tree.heading(c, text=c)
            self.err_tree.column(c, width=250)
        self.err_tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

    def browse_file(self, file_type):
        path = filedialog.askopenfilename(
            title="Выберите файл",
            filetypes=[("Excel files", "*.xlsx *.xls")]
        )
        if path:
            detected = self.processor.detect_file_type(path)
            if detected == 'unknown':
                messagebox.showwarning("Неизвестный формат",
                                       "Не удалось определить тип файла. Проверьте структуру столбцов.")
                return
            self.file_paths[detected] = path
            self.update_file_labels()

    def update_file_labels(self):
        labels = {
            'fio': self.fio_label,
            'phone': self.phone_label,
            'messages': self.msg_label
        }
        names = {
            'fio': 'Файл ФИО',
            'phone': 'Файл телефонов',
            'messages': 'Файл сообщений'
        }
        for key, label in labels.items():
            if self.file_paths[key]:
                filename = os.path.basename(self.file_paths[key])
                label.config(text="{}: {}".format(names[key], filename), fg="#1e3a8a")
            else:
                label.config(text="{}: не выбран".format(names[key]), fg="#999999")

    def load_files(self):
        if not all(self.file_paths.values()):
            messagebox.showwarning("Не все файлы выбраны",
                                   "Пожалуйста, выберите все три файла перед загрузкой.")
            return

        try:
            fio_path = self.file_paths['fio']
            phone_path = self.file_paths['phone']
            msg_path = self.file_paths['messages']

            self.processor.load_and_process(fio_path, phone_path, msg_path)
            self.update_ui()
            messagebox.showinfo("Успех",
                                "Данные загружены. Обработано записей: {}".format(len(self.processor.data)))
        except Exception as e:
            messagebox.showerror("Ошибка", "Не удалось обработать файлы:\n{}".format(e))

    def update_ui(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        for row in self.processor.data:
            self.tree.insert("", tk.END, values=(
                row["ID"], row["ФИО"], row["Пол"],
                row["Возрастная группа"], row["Категория"],
                row["Телефон"], row["Комментарий"]))

        for i in self.err_tree.get_children():
            self.err_tree.delete(i)
        for err in self.processor.errors:
            self.err_tree.insert("", tk.END, values=err)

        df = pd.DataFrame(self.processor.data)
        stats = "=== СВОДНАЯ СТАТИСТИКА ПО БАЗЕ ===\n\n"
        stats += "Всего абонентов: {}\n\n".format(len(df))

        stats += "--- Распределение по категориям ---\n"
        for cat, count in df['Категория'].value_counts().items():
            stats += "{}: {} чел.\n".format(cat, count)

        stats += "\n--- Возрастные группы ---\n"
        for age, count in df['Возрастная группа'].value_counts().sort_index().items():
            stats += "{}: {} чел.\n".format(age, count)

        stats += "\n--- Качество данных ---\n"
        stats += "Выявлено ошибок и замечаний: {}\n".format(len(self.processor.errors))

        self.stats_text.delete(1.0, tk.END)
        self.stats_text.insert(1.0, stats)

    def export_csv(self):
        if not self.processor.data:
            messagebox.showwarning("Нет данных", "Справочник пуст.")
            return
        out_file = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile="subscribers_export.csv",
            filetypes=[("CSV files", "*.csv")]
        )
        if not out_file:
            return
        try:
            pd.DataFrame(self.processor.data).to_csv(out_file, index=False, encoding="utf-8-sig")
            messagebox.showinfo("Готово", "Файл сохранён:\n{}".format(out_file))
        except Exception as e:
            messagebox.showerror("Ошибка сохранения", "Не удалось сохранить CSV:\n{}".format(e))


if __name__ == "__main__":
    root = tk.Tk()
    app = PhonebookApp(root)
    root.mainloop()