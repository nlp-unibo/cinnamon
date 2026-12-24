.. _limitations:

Limitations
*********************************************

**Every combination is derived.** Resolution derives and checks every combination of variants,
including those that a study never runs. The number of combinations is the product of the
number of values of each parameter. The time to sweep one parameter also grows faster than its
number of values, as :doc:`../reference/performance` measures.

**A dependency receives all variants.** A dependency names a registered key and cannot name one
derived key. :ref:`Selecting one variant of a dependency <select_variant>` describes how a study
uses a single variant.

**Overrides are not validated.** Values passed to ``Registry.from_key`` replace those of the
configuration without any check.

**Some mismatches need a deep check.** Resolution accepts a constructor parameter that the
configuration does not declare, since it may be passed at construction. It also does not check
a constructor inherited from another module. ``cmn-check --deep`` reports both.

**Configuration scripts are executed.** Loading a project executes its configuration scripts
and those of the external projects it uses. Load only projects that you trust.

**Launching and tracking are left to other tools.** Cinnamon offers no command-line overrides,
parallel launching, run directories, or experiment tracking. ``cmn-run`` runs the selected keys
one after another.

A key identifies a configuration, not a complete experiment. Reproducing a result also requires
the code, the data, the environment, the random state, and any override.
