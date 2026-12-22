# СРСП: Оптимизация расписания студента (Платформа Shift)
# Отдельный учебный пример. В основном приложении не используется.

# --- Часть 1. Организация данных ---
# Прибыль (доход) от каждого вида смен
profit_a = 40
profit_b = 30

# Доступные ресурсы студента
resources = {
    "энергия": 100,
    "время": 80,
    "заявки": 60
}

# Информация о сменах (название, прибыль, расход энергии, расход времени, расход заявок)
products = [
    ("Длинная смена (A)", profit_a, 2, 1, 1),
    ("Короткая смена (B)", profit_b, 1, 2, 1)
]

# Множество типов используемых ресурсов
resource_types = {"энергия", "время", "заявки"}


# --- Часть 4. Использование функций ---

def show_menu():
    """1. Отображение главного меню"""
    print("\n========== ПЛАТФОРМА SHIFT: ОПТИМИЗАЦИЯ СМЕН ==========")
    print("1. Просмотреть исходные данные (лимиты и смены)")
    print("2. Проверить ручной план расписания")
    print("3. Найти оптимальный план полным перебором")
    print("4. Найти план жадным алгоритмом")
    print("5. Сравнить методы оптимизации")
    print("6. Изменить исходные данные")
    print("7. Просмотреть остатки ресурсов")
    print("0. Выход")
    return input("Выберите действие: ")


def show_data():
    """2. Вывод исходных данных"""
    print("\n--- Исходные данные ---")
    print("Доступные ресурсы студента:")
    for res, val in resources.items():
        print(f" - {res.capitalize()}: {val}")
    
    print("\nДоступные смены (продукция):")
    for prod in products:
        print(f" - {prod[0]}: Доход = {prod[1]}, Требует: Энергия={prod[2]}, Время={prod[3]}, Заявки={prod[4]}")


def calculate_profit(x1, x2):
    """3. Расчёт общей прибыли"""
    return (x1 * products[0][1]) + (x2 * products[1][1])


def calculate_resources(x1, x2):
    """4. Расчёт расхода ресурсов"""
    used_energy = (x1 * products[0][2]) + (x2 * products[1][2])
    used_time = (x1 * products[0][3]) + (x2 * products[1][3])
    used_apps = (x1 * products[0][4]) + (x2 * products[1][4])
    return used_energy, used_time, used_apps


def check_constraints(x1, x2, custom_resources=None):
    """5. Проверка ограничений"""
    res_dict = custom_resources if custom_resources else resources
    used_energy, used_time, used_apps = calculate_resources(x1, x2)
    
    if used_energy > res_dict["энергия"]:
        return False, f"Превышен лимит энергии на {used_energy - res_dict['энергия']}"
    if used_time > res_dict["время"]:
        return False, f"Превышен лимит времени на {used_time - res_dict['время']}"
    if used_apps > res_dict["заявки"]:
        return False, f"Превышен лимит заявок на {used_apps - res_dict['заявки']}"
    
    return True, "План допустим"


def full_search(custom_resources=None, silent=False):
    """6. Поиск оптимального решения полным перебором"""
    res_dict = custom_resources if custom_resources else resources
    valid_plans = []
    max_profit = -1
    best_plan = (0, 0)
    
    # Ограничиваем перебор логичным максимумом (чтобы не гонять до бесконечности)
    max_x1 = res_dict["энергия"] // products[0][2] + 1
    max_x2 = res_dict["энергия"] // products[1][2] + 1
    
    for x1 in range(max_x1):
        for x2 in range(max_x2):
            is_valid, _ = check_constraints(x1, x2, res_dict)
            if is_valid:
                profit = calculate_profit(x1, x2)
                valid_plans.append((x1, x2, profit))
                if profit > max_profit:
                    max_profit = profit
                    best_plan = (x1, x2)
                    
    if not silent:
        print("\n--- Результат полного перебора ---")
        print(f"Оптимальное количество смен A: {best_plan[0]}")
        print(f"Оптимальное количество смен B: {best_plan[1]}")
        print(f"Максимальный доход: {max_profit}")
        u_e, u_t, u_a = calculate_resources(best_plan[0], best_plan[1])
        print(f"Остатки ресурсов: Энергия={res_dict['энергия']-u_e}, Время={res_dict['время']-u_t}, Заявки={res_dict['заявки']-u_a}")
        
    return best_plan[0], best_plan[1], max_profit


def greedy_search(custom_resources=None, silent=False):
    """7. Поиск решения жадным алгоритмом"""
    res_dict = custom_resources.copy() if custom_resources else resources.copy()
    
    # Вычисляем удельную ценность (прибыль на единицу самого дефицитного ресурса - энергии/сырья)
    ratio_a = products[0][1] / products[0][2] # 40 / 2 = 20
    ratio_b = products[1][1] / products[1][2] # 30 / 1 = 30
    
    # Жадный выбор: приоритет отдаем тому, у кого отношение больше
    queue = [1, 0] if ratio_b > ratio_a else [0, 1]
    
    x_counts = [0, 0]
    
    for idx in queue:
        prod = products[idx]
        while True:
            # Проверяем, можем ли добавить еще одну единицу
            test_x1 = x_counts[0] + (1 if idx == 0 else 0)
            test_x2 = x_counts[1] + (1 if idx == 1 else 0)
            
            is_valid, _ = check_constraints(test_x1, test_x2, res_dict)
            if is_valid:
                x_counts[0] = test_x1
                x_counts[1] = test_x2
            else:
                break # Ресурсы для данного продукта исчерпаны
                
    profit = calculate_profit(x_counts[0], x_counts[1])
    
    if not silent:
        print("\n--- Результат жадного алгоритма ---")
        print(f"Количество смен A: {x_counts[0]}")
        print(f"Количество смен B: {x_counts[1]}")
        print(f"Общий доход: {profit}")
        u_e, u_t, u_a = calculate_resources(x_counts[0], x_counts[1])
        print(f"Остатки ресурсов: Энергия={res_dict['энергия']-u_e}, Время={res_dict['время']-u_t}, Заявки={res_dict['заявки']-u_a}")
        
    return x_counts[0], x_counts[1], profit


def compare_methods():
    """8. Сравнение результатов двух методов"""
    print("\n--- Сравнение методов оптимизации ---")
    print("Запуск полного перебора...")
    f_x1, f_x2, f_profit = full_search(silent=True)
    
    print("Запуск жадного алгоритма...")
    g_x1, g_x2, g_profit = greedy_search(silent=True)
    
    print(f"{'Метод':<20} | {'Смены A':<10} | {'Смены B':<10} | {'Доход':<10}")
    print("-" * 55)
    print(f"{'Полный перебор':<20} | {f_x1:<10} | {f_x2:<10} | {f_profit:<10}")
    print(f"{'Жадный алгоритм':<20} | {g_x1:<10} | {g_x2:<10} | {g_profit:<10}")
    
    if f_profit > g_profit:
        print("\nВывод: Полный перебор нашел более оптимальное решение. "
              "Жадный алгоритм застрял в локальном максимуме, "
              "отдав приоритет сменам B, что привело к быстрому истощению лимита времени.")
    else:
        print("\nВывод: Оба метода нашли одинаково оптимальное решение.")


# --- Часть 5. Главное меню и основной цикл ---
def main():
    while True:
        choice = show_menu()
        
        if choice == '1':
            show_data()
            
        elif choice == '2':
            # Часть 2. Проверка производственного плана
            try:
                x1 = int(input("Введите количество длинных смен (A): "))
                x2 = int(input("Введите количество коротких смен (B): "))
                
                if x1 < 0 or x2 < 0:
                    print("Ошибка: Количество смен не может быть отрицательным!")
                    continue
                    
                is_valid, msg = check_constraints(x1, x2)
                if is_valid:
                    print(f"Успешно! {msg}. Общий доход составит: {calculate_profit(x1, x2)}")
                else:
                    print(f"План недопустим! {msg}")
                    
            except ValueError:
                print("Ошибка: Введите целые числа!")
                
        elif choice == '3':
            full_search()
            
        elif choice == '4':
            greedy_search()
            
        elif choice == '5':
            compare_methods()
            
        elif choice == '6':
            try:
                e = int(input("Введите новый лимит энергии: "))
                t = int(input("Введите новый лимит времени: "))
                a = int(input("Введите новый лимит заявок: "))
                resources["энергия"] = e
                resources["время"] = t
                resources["заявки"] = a
                print("Данные успешно обновлены!")
            except ValueError:
                print("Ошибка ввода!")
                
        elif choice == '7':
            u_e, u_t, u_a = calculate_resources(0, 0)
            print(f"Текущие базовые лимиты: Энергия={resources['энергия']}, Время={resources['время']}, Заявки={resources['заявки']}")
            
        elif choice == '0':
            print("Завершение работы программы. Успешных смен в Shift!")
            break
            
        else:
            print("Неверный выбор. Пожалуйста, попробуйте снова.")

if __name__ == "__main__":
    main()