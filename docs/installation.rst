Installation
============

Install the plugin using `pip`:

.. code-block:: shell

   $ pip install sphinx-click

Alternatively, install from source by cloning this repo then running `pip`
locally:

.. code-block:: shell

   $ pip install .

*sphinx-click* supports both `click`__ and `asyncclick`__. Install *asyncclick*
if your application uses it. The appropriate library is selected for each
command, so both kinds of application can be documented in the same build.

.. important::

   Both the package you're referencing and any dependencies **must be
   installed**.

.. __: https://pypi.org/project/click/
.. __: https://pypi.org/project/asyncclick/
