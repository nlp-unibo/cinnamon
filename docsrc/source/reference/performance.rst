.. _performance:

Performance
*********************************************

Resolution takes milliseconds for a typical project. A project with 210 registrations and 2,000
dependencies resolves in 36 ms on the machine described below.

=============================================
Measured times
=============================================

``benchmarks/dag_scaling.py`` measures the resolution of synthetic projects of five shapes:

.. list-table::
    :header-rows: 1
    :widths: 40 16 16 16 12

    * - Shape
      - Registrations
      - Dependencies
      - Derived keys
      - Time (ms)
    * - Independent registrations
      - 1,000
      - 0
      - 0
      - 31
    * -
      - 2,000
      - 0
      - 0
      - 63
    * - Chain, where each registration depends on the previous one
      - 250
      - 249
      - 0
      - 13
    * -
      - 500
      - 499
      - 0
      - 27
    * - Shared dependencies, where many registrations use the same ones
      - 210
      - 2,000
      - 0
      - 36
    * -
      - 410
      - 4,000
      - 0
      - 74
    * - Variants spread over many registrations
      - 250
      - 0
      - 750
      - 61
    * -
      - 500
      - 0
      - 1,500
      - 123
    * - Sweep of one parameter, used by one dependent configuration
      - 2
      - 1
      - 998
      - 164
    * -
      - 2
      - 1
      - 1,998
      - 456

The times are the best of three runs with cinnamon 4.0.1 and Python 3.12 on an AMD Ryzen 9 5900.
They exclude the check of components, since these registrations have none. Run the benchmark to
measure another machine:

.. code-block:: bash

    python benchmarks/dag_scaling.py

``--quick`` measures small shapes only, and ``--repeats`` sets the number of runs per shape. The
script also compares each time with a linear model, whose costs are set by ``--registration-ms``,
``--edge-ms``, and ``--variant-key-ms``.

=============================================
What the time depends on
=============================================

The time grows linearly with registrations, with dependencies, and with derived keys spread over
many registrations. On this machine, a registration costs about 0.03 ms and a derived key about
0.07 ms.

A sweep of one parameter grows faster than its number of values. Each derived configuration
copies the list of values it was derived from, so doubling a sweep of 500 values multiplies the
time by 2.8.

The number of derived keys usually matters most, since it is the product of the number of values
of each parameter. If a project resolves slowly, count its keys with ``cmn-build`` first.

=============================================
Order and depth
=============================================

Resolution visits the dependency graph so that each dependency precedes the configurations that
use it. The test suite verifies three consequences:

1. Five registrations resolved in all 120 orders yield the same keys with the same amount of work.
2. A chain of 1,500 dependent configurations resolves under the default recursion limit of Python,
   which is 1,000.
3. Without variants, each registration is expanded once, plus once per dependency.

=============================================
Importing components
=============================================

Resolution does not import the components of a project without errors. The time to import a
library such as PyTorch or scikit-learn is thus spent only when a component is constructed.
