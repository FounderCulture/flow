#!/usr/bin/env zsh

# Install dependency
PORT=8888

export PB_ROOT=~/projects/smartcontext/myhandbook

export JUPYTER=${PB_ROOT}/env/bin/jupyter
export PYTHONPATH=~/projects:$PYTHONPATH

$JUPYTER serverextension enable --py jupyter_http_over_ws
jupyter nbextensions_configurator enable --user

$JUPYTER notebook \
  --NotebookApp.allow_origin='https://colab.research.google.com' \
  --port=$PORT \
  --NotebookApp.port_retries=0 \
  --ip='0.0.0.0' \
  --no-browser

$JUPYTER nbextension enable zenmode/main
$JUPYTER nbextension enable nbextensions_configurator/config_menu/main
$JUPYTER nbextension enable collapsible_headings/main
$JUPYTER nbextension enable execute_time/ExecuteTime
$JUPYTER nbextension enable codefolding/main
$JUPYTER nbextension enable toggle_all_line_numbers/main
$JUPYTER nbextension enable jupyter-js-widgets/extension
$JUPYTER nbextension enable codefolding/edit
$JUPYTER nbextension enable scratchpad/main
$JUPYTER nbextension enable hinterland/hinterland
$JUPYTER nbextension enable toc2/main
$JUPYTER nbextension enable livemdpreview/livemdpreview