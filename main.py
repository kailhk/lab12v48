#Лабораторна робота No 12
#Варіант 48. Аудит римських номерів архівних томів
#Аудит римських номерів архівних томів
import json
import re
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import wraps


#значення символів за умовою
SYMBOL_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
#таблиця для канонічного подання
CANONICAL_TABLE = [
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
    (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
]


#предметний запис
@dataclass
class VolumeLabel:
    volume: str
    roman: str

#декоратор, який рахує виклики та зберігає результат, виняток і метадані
def count_calls(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        wrapper.calls += 1
        wrapper.last_result = None
        wrapper.last_exception = None
        try:
            result = function(*args, **kwargs)
        except Exception as error:
            wrapper.last_exception = error
            raise
        wrapper.last_result = result
        return result

    wrapper.calls = 0
    wrapper.last_result = None
    wrapper.last_exception = None
    return wrapper

#синтаксична перевірка одного рядка таблиці
@count_calls
def check_line(line: str) -> tuple[str, str]:
    parts = line.split(",")
    if len(parts) != 2:
        raise ValueError("Має бути рівно два поля")
    volume = parts[0]
    roman = parts[1]
    if not re.match(r'^[A-Z]{1,8}$', volume):
        raise ValueError("Некоректний код тому")
    if not re.match(r'^[A-Za-z0-9_]{1,80}$', roman):
        raise ValueError("Некоректне позначення")
    return (volume, roman)

#читання римського числа: символ перед більшим віднімаємо, інші додаємо
def read_roman(text):
    if text == "":
        return None
    total = 0
    for i in range(len(text)):
        if text[i] not in SYMBOL_VALUES:
            return None
        value = SYMBOL_VALUES[text[i]]
        if i + 1 < len(text) and text[i + 1] in SYMBOL_VALUES and SYMBOL_VALUES[text[i + 1]] > value:
            total -= value
        else:
            total += value
    return total

#канонічне подання числа добором найбільшого доступного значення
def to_roman(number):
    result = ""
    for value, symbol in CANONICAL_TABLE:
        while number >= value:
            result += symbol
            number -= value
    return result

#значення правильного номера, а для неправильного None (функція на рівні модуля для робочих процесів)
def calculate_value(roman):
    number = read_roman(roman)
    if number is None or not (1 <= number <= 3999):
        return None
    if to_roman(number) != roman:#зворотний запис має збігатися
        return None
    return number


#модель проєкту
class RomanNumerals:
    def __init__(self, volume_labels: list) -> None:
        self.volume_labels = list(volume_labels)
        self.rejected = 0
        self.checks = 0

    def get_values(self):
        return [calculate_value(roman) for volume, roman in self.volume_labels]

    def validate_volume_labels(self) -> list[str]:
        lines = []
        values = self.get_values()
        for i in range(len(self.volume_labels)):
            volume = self.volume_labels[i][0]
            if values[i] is None:
                lines.append(f"Число: {volume} -")
            else:
                lines.append(f"Число: {volume} {values[i]}")
        return lines

    def repair_roman_volume_labels(self) -> list[str]:
        lines = []
        values = self.get_values()
        for i in range(len(self.volume_labels)):
            volume, roman = self.volume_labels[i]
            if values[i] is not None:
                continue#правильні номери не виправляємо
            found = set()
            for j in range(len(roman)):
                variant = roman[:j] + roman[j + 1:]#вилучаємо рівно один символ
                variant_value = calculate_value(variant)
                if variant_value is not None:
                    found.add(variant_value)#різні канонічні результати
            if found:
                lines.append(f"Виправлення номера: {volume} {len(found)} {to_roman(min(found))}")
            else:
                lines.append(f"Виправлення номера: {volume} 0 -")
        return lines

    def verify_parallel(self):
        #незалежні обчислення значень послідовно та у двох робочих процесах
        romans = [roman for volume, roman in self.volume_labels]
        if not romans:
            return
        sequential = [calculate_value(roman) for roman in romans]
        with ProcessPoolExecutor(max_workers=2) as pool:
            parallel = list(pool.map(calculate_value, romans))
        if sequential != parallel:
            raise RuntimeError("Результати режимів не збігаються.")


#перетворення тексту введення на модель
def read_roman_labels(source: str) -> RomanNumerals:
    accepted = []
    rejected = 0
    calls_before = check_line.calls
    lines = source.splitlines()
    for line in lines[1:]:#перший рядок це заголовок
        if line.strip() == "":
            continue
        try:
            accepted.append(check_line(line))
        except ValueError:
            rejected += 1#неправильний рядок відхиляємо цілком
    model = RomanNumerals(accepted)
    model.rejected = rejected
    model.checks = check_line.calls - calls_before
    return model

#збереження та читання знімка
def save_snapshot(model, path):
    data = []
    for volume, roman in model.volume_labels:
        label = VolumeLabel(volume=volume, roman=roman)#предметний запис
        data.append({"volume": label.volume, "roman": label.roman})
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_snapshot(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [(item["volume"], item["roman"]) for item in data]


def main():
    #введення рядок за рядком до кінця введення
    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        lines.append(line)
    source = "\n".join(lines)

    model = read_roman_labels(source)
    save_snapshot(model, "records.json")
    loaded = RomanNumerals(load_snapshot("records.json"))#знімок читаємо перед обчисленням
    loaded.rejected = model.rejected
    loaded.checks = model.checks

    loaded.verify_parallel()

    print(f"Прийнято: {len(loaded.volume_labels)}")
    print(f"Відхилено: {loaded.rejected}")
    print(f"Перевірок: {loaded.checks}")
    for line in loaded.validate_volume_labels():
        print(line)
    for line in loaded.repair_roman_volume_labels():
        print(line)


if __name__ == '__main__':
    main()
