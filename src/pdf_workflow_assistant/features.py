"""Release-level feature switches for functionality that is still being tuned.

The GUI, workflow layer, and report/detail helpers check these constants before
showing or running unfinished features. This keeps future work in the repository
without exposing it in the packaged release.
"""

# The implementation remains available for development, but this release hides
# and disables filename/client-name checking until its workflow is finalized.
ENABLE_NAME_CHECKS = False
