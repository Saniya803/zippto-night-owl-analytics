"""Run each shipped notebook's Python cells in a fresh namespace.

This checks execution/consistency even where Jupyter's TCP kernel is restricted.
It does not replace a user's final VS Code kernel / interactive rendering check.
"""
import nbformat
import plotly.graph_objects as go
import pytest
from src.data_loader import ROOT
from src.pipeline import verify_artifacts

@pytest.mark.integration
@pytest.mark.parametrize("filename",[
    "02_data_cleaning.ipynb","03_unit_economics.ipynb","04_business_analysis.ipynb",
    "05_experiment_analysis.ipynb","06_bonus_analysis.ipynb"])
def test_notebook_python_cells(filename,monkeypatch):
    # Serialize every chart instead of opening a browser.
    monkeypatch.setattr(go.Figure,"show",lambda self,*a,**k:self.to_json())
    book=nbformat.read(ROOT/"notebook"/filename,as_version=4)
    nbformat.validate(book)
    scope={"display":lambda *args,**kwargs: None,"__name__":"__main__"}
    for i,cell in enumerate(book.cells):
        if cell.cell_type=="code":
            exec(compile(cell.source,f"{filename}:cell-{i}","exec"),scope)
    verify_artifacts()
