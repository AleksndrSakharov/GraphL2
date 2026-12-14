# Практика 2. Подсчёт треугольников в Galois

Библиотека № 2, задача № 5 из `Графы_Практика2.pdf`. Треугольник — три различные вершины простого неориентированного графа, между каждой парой которых есть ребро. Сборка использует Galois 6.0.0 из фиксированного коммита `b67f942` и приложение Lonestar `triangle-counting-cpu`. [Исходники Galois](https://github.com/IntelligentSoftwareSystems/Galois/tree/b67f94206a8c47fd414446621f6633a31c49fd98)

## Перенос на виртуальную машину с Linux

Архив `GraphL2-linux.tar.gz` содержит скрипты, исходники Galois, готовые графы и предыдущие замеры WSL. Скопируйте его в домашнюю папку Ubuntu через общую папку виртуальной машины и задайте путь к архиву.

```bash
archive="$HOME/GraphL2-linux.tar.gz"
```

После публикации архива в ветке `main` его можно получить вместе с репозиторием. Если выбрали Git, задайте путь к архиву в клонированной копии.

```bash
git clone https://github.com/AleksndrSakharov/GraphL2.git "$HOME/GraphL2-git"
archive="$HOME/GraphL2-git/GraphL2-linux.tar.gz"
```

Распакуйте архив в отдельный каталог и из него выполните команды сборки и запуска из следующих разделов.

```bash
mkdir -p "$HOME/GraphL2"
tar -xzf "$archive" -C "$HOME/GraphL2"
cd "$HOME/GraphL2"
```

## Сборка в Ubuntu 24.04

Если используете WSL, откройте Ubuntu из PowerShell сразу в папке проекта. В виртуальной машине продолжайте работу в распакованном каталоге.

```powershell
wsl -d Ubuntu --cd /mnt/d/Proga/GraphL2
```

Установите зависимости в Ubuntu один раз. Исходники Galois из переносимого архива скрипт возьмёт из `.work/`.

```bash
sudo apt-get update
sudo apt-get install -y build-essential cmake curl ca-certificates \
  libboost-iostreams-dev libboost-serialization-dev libfmt-dev llvm-14-dev \
  libnuma-dev zlib1g-dev python3 python3-venv
bash scripts/build_galois.sh
```

Скрипт распаковывает исходники в `.work/` и при необходимости скачивает их. Затем он настраивает CMake в режиме `Release` и собирает цели `triangle-counting-cpu` и `graph-convert`. По умолчанию каталог сборки — `.work/build`, а число параллельных задач сборки — 4. Можно передать `SRC_DIR`, `BUILD_DIR`, `LLVM_DIR` или `JOBS` через переменные окружения. Для виртуальной машины можно запустить `JOBS=2 bash scripts/build_galois.sh`. Указанный при сборке `BUILD_DIR` можно передать и скрипту замеров. [Руководство по сборке Galois](https://github.com/IntelligentSoftwareSystems/Galois/blob/b67f94206a8c47fd414446621f6633a31c49fd98/README.md)

Эквивалентные команды CMake для уже распакованных исходников в Ubuntu 24.04.

```bash
SRC_DIR="$PWD/.work/Galois-b67f94206a8c47fd414446621f6633a31c49fd98"
BUILD_DIR="$PWD/.work/build"
cmake -S "$SRC_DIR" -B "$BUILD_DIR" -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_TESTING=OFF -DLLVM_DIR=/usr/lib/llvm-14/lib/cmake/llvm
cmake --build "$BUILD_DIR" --target triangle-counting-cpu graph-convert --parallel 4
```

## Запуск задачи и проверка

```bash
python3 scripts/prepare_graphs.py sanity
TC=.work/build/lonestar/analytics/cpu/triangle-counting/triangle-counting-cpu
"$TC" graphs/sanity/triangle3.gr -symmetricGraph -algo=orderedCount -t=1
```

Ожидаемая строка — `Num Triangles: 1`. Ключ `-symmetricGraph` обязателен и сообщает приложению, что каждое ребро представлено двумя дугами. Параметр `-t` задаёт число потоков, `-algo` выбирает `orderedCount`, `nodeiterator` или `edgeiterator`. [Документация приложения](https://github.com/IntelligentSoftwareSystems/Galois/blob/b67f94206a8c47fd414446621f6633a31c49fd98/lonestar/analytics/cpu/triangle-counting/README.md)

```bash
"$TC" --help
.work/build/tools/graph-convert/graph-convert --gr2edgelist --edgeType=void \
  graphs/sanity/triangle3.gr .work/triangle3.el
python3 scripts/prepare_graphs.py reference graphs/sanity/diamond4.mtx
python3 scripts/run_benchmark.py --graphs graphs/sanity \
  --algorithms orderedCount nodeiterator edgeiterator --threads 1 2 \
  --runs 1 --warmups 0 --output "results/sanity-$(date +%s)"
```

В `.work/triangle3.el` получится шесть строк с дугами. В `graphs/sanity` есть цикл из трёх вершин (1 треугольник), путь (0), полный граф из пяти вершин (10), ромб с диагональю (2) и несвязный граф с изолированной вершиной (2).

## Десять графов для экспериментов

Копии всех графов уже подготовлены в `graphs/`. Эти команды воспроизводят набор. NetworKit требуется для генерации R-MAT.

```bash
python3 scripts/prepare_graphs.py suitesparse
python3 -m venv .venv
.venv/bin/python -m pip install 'networkit==11.2.1'
.venv/bin/python scripts/prepare_graphs.py synthetic
```

Скрипт SuiteSparse использует уже имеющиеся `.mtx`, затем ищет архивы в `.work/downloads/` и при необходимости скачивает их. Для чужого файла Matrix Market выполните `python3 scripts/prepare_graphs.py convert путь/граф.mtx`. Для каждого входа сохраняются бинарный симметричный `.gr` и соседний `.json` с числом вершин, рёбер и эталонным числом треугольников. Конвертер переводит индексы с 1 на 0, сохраняет изолированные вершины, убирает петли, нулевые значения и дубликаты, а каждую пару вершин записывает в обоих направлениях. Формат `.gr` хранит концы диапазонов смежности и массив идентификаторов соседей. [Формат FileGraph в исходниках Galois](https://github.com/IntelligentSoftwareSystems/Galois/blob/b67f94206a8c47fd414446621f6633a31c49fd98/libgalois/src/FileGraph.cpp#L44)

Эталонный подсчёт ориентирует каждое ребро по паре (степень вершины, идентификатор). Он пересекает множества исходящих соседей для ориентированных рёбер. В порядке трёх вершин `u < v < w` вершина `w` попадает в пересечение для ребра `u → v` ровно один раз.

| SuiteSparse, каталог `graphs/suitesparse` | Вершины | Рёбра | Треугольники |
|---|---:|---:|---:|
| [ca-GrQc](https://sparse.tamu.edu/SNAP/ca-GrQc) | 5 242 | 14 484 | 48 260 |
| [ca-HepTh](https://sparse.tamu.edu/SNAP/ca-HepTh) | 9 877 | 25 973 | 28 339 |
| [ca-CondMat](https://sparse.tamu.edu/SNAP/ca-CondMat) | 23 133 | 93 439 | 173 361 |
| [ca-AstroPh](https://sparse.tamu.edu/SNAP/ca-AstroPh) | 18 772 | 198 050 | 1 351 441 |
| [email-Enron](https://sparse.tamu.edu/SNAP/email-Enron) | 36 692 | 183 831 | 727 044 |

| R-MAT, каталог `graphs/synthetic` | Вершины | Рёбра | Треугольники |
|---|---:|---:|---:|
| rmat-n100-ef8 | 100 | 800 | 1 154 |
| rmat-n500-ef8 | 500 | 4 000 | 2 313 |
| rmat-n2000-ef8 | 2 000 | 16 000 | 4 327 |
| rmat-n10000-ef8 | 10 000 | 80 000 | 9 248 |
| rmat-n10000-ef32 | 10 000 | 320 000 | 444 300 |

R-MAT использует генератор из ноутбука первой практики `ParallelGraphGenerator/lab_rmat.ipynb` с вероятностями `(0.45, 0.15, 0.15, 0.25)`. Выбраны четыре размера при `edgeFactor=8` и второй уровень плотности для 10 000 вершин. Для воспроизводимости перед каждой генерацией устанавливаются один поток и seed 42. [NetworKit 11.2.1](https://pypi.org/project/networkit/11.2.1/)

## Серия замеров и Slurm

Для виртуальной машины с двумя доступными CPU можно сразу выполнить замеры на готовых графах.

```bash
python3 scripts/run_benchmark.py --graphs graphs/suitesparse graphs/synthetic \
  --algorithms orderedCount nodeiterator edgeiterator --threads 1 2 \
  --runs 5 --output results/linux
```

Сводка появится в `results/linux/summary.csv`, отдельные замеры — в `results/linux/runs.csv`. Проверьте число доступных CPU командой `nproc`. Если доступен один CPU, укажите `--threads 1`. При повторном замере задайте новый каталог в `--output`.

Для серии на четырёх конфигурациях потоков в WSL используйте следующую команду.

```bash
python3 scripts/run_benchmark.py --graphs graphs/suitesparse graphs/synthetic \
  --algorithms orderedCount nodeiterator edgeiterator --threads 1 2 4 8 \
  --runs 5 --output "results/wsl-$(date +%s)"
```

Скрипт проверяет число треугольников и фактическое число потоков в каждом запуске. По умолчанию один прогрев на комбинацию предшествует замерам. В `runs.csv` записываются отдельные измерения, в `summary.csv` — медианы, ускорение относительно одного потока для того же графа и алгоритма и эффективность по времени ядра. Логи Galois сохраняются в `logs/`.

`wall_s` измеряет полный процесс с чтением графа, а `kernel_ms` берётся из таймера Galois `Timer_0`. У `edgeiterator` в этот таймер входит построение списка рёбер для обхода. Таймер округляет вниз до миллисекунд и пропускает значения меньше 1 мс. Для таких запусков поле `kernel_ms` пустое. Если хотя бы один повтор короче 1 мс, медиана ядра и производные показатели для этой комбинации остаются пустыми. [Таймер Galois](https://github.com/IntelligentSoftwareSystems/Galois/blob/b67f94206a8c47fd414446621f6633a31c49fd98/libgalois/src/Timer.cpp#L60)

На «Лобачевском» перенесите `scripts/` и подготовленные `graphs/`, соберите Galois под Linux с доступными на кластере CMake, GCC, Boost, LLVM и fmt. Сборка по умолчанию оптимизируется под архитектуру узла сборки. Из корня проекта отправьте задание Slurm. Параметры раздела и проекта указываются при подаче, если они требуются вашей учётной записи.

```bash
sbatch scripts/triangles.sbatch
```

Задание выделяет один узел и 16 CPU для одного процесса. Для каждого графа проверяются 1, 2, 4, 8 и 16 потоков. Параметр `--cpus-per-task` при подаче задания меняет предел. В журнал Slurm пишутся имя узла и `lscpu`, результаты сохраняются в `results/slurm-<JOB_ID>/`. Замеры WSL подходят для локальной проверки, а для отчёта о кластере нужны CSV с узла «Лобачевского».

## Результаты локальной проверки

Сборка и замеры выполнены в Ubuntu 24.04.3 под WSL 2 на Intel Core i5-12400F с 6 ядрами и 12 логическими CPU. Использованы GCC 13.3.0, CMake 3.28.3 и LLVM 14. На десяти графах выполнено 600 измерений с 1, 2, 4 и 8 потоками. Все ответы совпали с эталоном. Файлы [сводки](results/wsl/summary.csv) и [отдельных замеров](results/wsl/runs.csv) находятся в `results/wsl`.

Медианное время ядра на `rmat-n10000-ef32`, миллисекунды.

| Алгоритм | 1 поток | 2 потока | 4 потока | 8 потоков |
|---|---:|---:|---:|---:|
| orderedCount | 53 | 27 | 14 | 10 |
| nodeiterator | 338 | 185 | 88 | 54 |
| edgeiterator | 84 | 46 | 25 | 16 |

На этом графе `orderedCount` имел наименьшее время ядра при каждом числе потоков. При переходе с одного до восьми потоков ядро ускорилось в 5,3 раза. Полное время процесса составило 114,9 мс на одном потоке, 73,4 мс на четырёх и 96,2 мс на восьми. На `rmat-n100-ef8` время ядра `orderedCount` на одном потоке было меньше разрешения таймера, а полное время выросло с 29,9 до 37,5 мс при переходе к восьми потокам.

## Как устроен Galois

- `lonestar/analytics/cpu/triangle-counting/Triangles.cpp` — приложение. `main` инициализирует среду общей памяти, читает граф и выбирает алгоритм. При чтении списки смежности сортируются по идентификатору соседа. По эвристике распределения степеней приложение может сначала перенумеровать вершины по степени. [Triangles.cpp](https://github.com/IntelligentSoftwareSystems/Galois/blob/b67f94206a8c47fd414446621f6633a31c49fd98/lonestar/analytics/cpu/triangle-counting/Triangles.cpp)
- `libgalois/include/galois/graphs/LC_CSR_Graph.h` — представление графа в памяти в формате CSR. У приложения нет данных на вершинах и рёбрах. В фазе подсчёта потоки читают общие списки смежности, а диапазоны соседей доступны через смещения CSR. [LC_CSR_Graph.h](https://github.com/IntelligentSoftwareSystems/Galois/blob/b67f94206a8c47fd414446621f6633a31c49fd98/libgalois/include/galois/graphs/LC_CSR_Graph.h)
- `galois::do_all` выполняет независимые итерации. `nodeiterator` распределяет вершины и для вершины `v` ищет замыкание пары соседей `a < v < b` бинарным поиском. `edgeiterator` формирует `InsertBag` рёбер `a < b` и параллельно пересекает списки их соседей, оставляя вершины между концами ребра. `orderedCount` распределяет вершины и считает упорядоченные тройки `w < v < n` линейным проходом по отсортированным спискам. [Реализации алгоритмов](https://github.com/IntelligentSoftwareSystems/Galois/blob/b67f94206a8c47fd414446621f6633a31c49fd98/lonestar/analytics/cpu/triangle-counting/Triangles.cpp#L180)
- Стоимость итераций зависит от степеней вершин. В основных циклах `galois::steal()` позволяет свободному потоку забрать часть работы другого потока, а `chunk_size<64>()` задаёт гранулярность при перераспределении. `GAccumulator` добавляет промежуточные значения в локальные счётчики потоков и объединяет их вызовом `reduce()`. [Распределение работы](https://github.com/IntelligentSoftwareSystems/Galois/blob/b67f94206a8c47fd414446621f6633a31c49fd98/libgalois/include/galois/runtime/Executor_DoAll.h), [редукции](https://github.com/IntelligentSoftwareSystems/Galois/blob/b67f94206a8c47fd414446621f6633a31c49fd98/libgalois/include/galois/Reduction.h)
