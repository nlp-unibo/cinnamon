.. _comparison:

Comparison with other libraries
*********************************************

This page is for readers who know Hydra, Gin, Fiddle, jsonargparse, or Confection. It
describes what changes with cinnamon, and when another library is the better choice.

The libraries differ mainly in what a configuration describes. In cinnamon, a configuration
declares the admissible values of its parameters, and thus a set of runs. In the other
libraries, a configuration holds the values of one run, and a set of runs is defined
elsewhere.

The results come from the public `cinnamon-comparisons
<https://github.com/nlp-unibo/cinnamon-comparisons>`_ repository, which contains every
implementation, the scripts, and the measurements. They refer to cinnamon 4.0.1, Hydra 1.3.8,
Gin 0.5.0, Fiddle 0.3.1, jsonargparse 4.53.0, and Confection 1.3.4. The benchmarks were
written by the author of cinnamon.

=============================================
Finding familiar concepts
=============================================

.. list-table::
    :header-rows: 1
    :widths: 18 41 41

    * - Library
      - In that library
      - In cinnamon
    * - Hydra
      - YAML file in a config group, with an optional dataclass schema
      - ``Configuration`` class
    * -
      - ``_target_``
      - ``component`` of a registration
    * -
      - Defaults list, and interpolations such as ``${model}``
      - Parameter holding a ``RegistrationKey``
    * -
      - Multirun sweep
      - ``variants`` of each parameter
    * -
      - Config search path
      - ``external_directories``
    * - Gin
      - Binding such as ``Model.num_heads = 8``
      - Parameter of a ``Configuration``
    * -
      - ``@gin.configurable``
      - Registration, which leaves the component unchanged
    * -
      - Reference such as ``@Model()``
      - Parameter holding a ``RegistrationKey``
    * - Fiddle
      - ``fdl.Config(Model, ...)``
      - ``Configuration`` class and its registration
    * -
      - ``fdl.build(config)``
      - ``Registry.from_key(key)``
    * -
      - Sweep flag
      - ``variants`` of each parameter
    * - jsonargparse
      - ``class_path`` and ``init_args``
      - ``component`` of a registration, and the configuration
    * -
      - Types and ranges in component signatures
      - Types and ranges in the configuration
    * - Confection
      - Registered function, such as ``@models = "transformer.v1"``
      - ``RegistrationKey``
    * -
      - ``registry.resolve(config)``
      - ``Registry.from_key(key)``

=============================================
When an error is detected
=============================================

The first benchmark injects seven errors into the same pipeline, written with each library. It
records the first stage that fails. Each implementation uses only the declarations that its
library offers:

.. list-table::
    :header-rows: 1
    :widths: 28 12 12 12 12 12 12

    * - Error
      - cinnamon
      - Hydra
      - Gin
      - Fiddle
      - jsonargparse
      - Confection
    * - Unknown parameter
      - loading
      - loading
      - loading
      - loading
      - loading
      - loading
    * - Wrong type
      - loading
      - loading
      - running
      - running
      - loading
      - loading
    * - Value out of range
      - loading
      - never
      - never
      - never
      - never
      - never
    * - Violated condition
      - loading
      - never
      - never
      - never
      - never
      - never
    * - Unresolved reference
      - loading
      - loading
      - loading
      - loading
      - loading
      - construction
    * - Unknown parameter in an extending configuration
      - loading
      - loading
      - loading
      - loading
      - loading
      - loading
    * - Misspelled component path
      - loading
      - construction
      - loading
      - loading
      - loading
      - loading

*Loading* precedes the construction of any component, and *never* means that the run completes
with the wrong configuration. The Hydra column uses dataclass schemas. With YAML files alone,
Hydra detects unknown parameters at construction and wrong types while running.

Two facts put this table in context. First, every other library detects the out-of-range value
and the violated condition while loading, once the user writes a validation hook, such as the
``__post_init__`` method of a Hydra schema. Second, jsonargparse can declare ranges in the
signatures of components, whereas the components of this benchmark declare none.

---------------------------------------------
Errors within a sweep
---------------------------------------------

Three of the libraries define sweeps. When one alternative value of a sweep is out of range,
they behave differently:

.. list-table::
    :header-rows: 1
    :widths: 25 75

    * - Library
      - Behavior
    * - cinnamon
      - Rejects the invalid combination while loading, and runs the valid one
    * - Hydra, with a hook
      - Completes the first run, then detects the error
    * - Fiddle, with a hook
      - Stops before the first run, without running the valid combination

Without a hook, Hydra and Fiddle complete both runs.

=============================================
Reusing the configuration of another project
=============================================

The second benchmark lets a study use the models of two external projects. Both models have the
same name and declare alternative values:

.. list-table::
    :header-rows: 1
    :widths: 16 28 26 30

    * - Library
      - Reference
      - Two models with the same name
      - Alternative values
    * - cinnamon
      - Registration key
      - Distinguished by namespace
      - Follow the key, and invalid combinations are rejected
    * - Hydra
      - File name on the search path
      - The first project on the path is used
      - In a separate sweep file, which fixes the position of the model
    * - Gin
      - Included file
      - Distinguished by module
      - Written by the user
    * - Fiddle
      - Imported function
      - Distinguished by module
      - In a sweep function, whose parameter paths the study rewrites
    * - jsonargparse
      - File path
      - Distinguished by path
      - Written by the user
    * - Confection
      - Name of a registered function
      - The function registered last is used
      - Written by the user

=============================================
Time to check a sweep
=============================================

The third benchmark produces and checks the configurations of a sweep over one parameter,
before constructing any component. Times are the median of five runs, in milliseconds:

.. list-table::
    :header-rows: 1
    :widths: 40 20 20 20

    * - Library
      - 10 values
      - 100 values
      - 1,000 values
    * - cinnamon
      - 14
      - 49
      - 775
    * - Fiddle, with a hook
      - 3
      - 22
      - 219
    * - Hydra, with dataclass schemas
      - 458
      - 4,437
      - 44,750

Fiddle is the fastest. The Hydra times exclude launching the runs. The other libraries define
no sweep.

=============================================
Choosing a library
=============================================

.. list-table::
    :header-rows: 1
    :widths: 20 80

    * - Library
      - Recommended when
    * - cinnamon
      - A study compares many combinations constrained by conditions, or several projects share
        configurations
    * - Hydra
      - Runs are launched in parallel or on a cluster, or users change values from the command
        line
    * - Gin
      - Parameters are spread over many functions of existing code, and few of them constrain
        each other
    * - Fiddle
      - Python code builds and modifies one configuration at a time, or sweeps are large and
        rarely constrained
    * - jsonargparse
      - Each run is one command, and component signatures already declare types and ranges
    * - Confection
      - A pipeline is stored and shared as one file, and its components come from several
        packages

A study that only needs to check combinations can also use Pydantic with a loop. It checks them
faster than cinnamon, but provides no keys to name a combination, search for it, or use it from
another project.

:doc:`concepts/limitations` lists what cinnamon does not offer.
