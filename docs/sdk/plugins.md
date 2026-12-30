# Plugin module

A plugin is a `PluginHandler` class that Kili runs on the events of the projects it is activated
on. To write, test and upload one, read [How plugins work](tutorials/plugins_guide.md) and the
[plugin development tutorial](tutorials/plugins_development.md).

## Model for Plugins

::: kili.services.plugins.model.PluginCore
    options:
      show_source: false
      filters:
        - "!^__"
        - "!^on_event$"

## Receiving Kili events

::: kili.services.plugins.events.on_kili_event
    options:
      show_source: false

## Queries

::: kili.entrypoints.queries.plugins.__init__.QueriesPlugins

## Mutations

::: kili.entrypoints.mutations.plugins.__init__.MutationsPlugins
