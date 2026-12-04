"""Synthetic saved workbook fixtures; never reads factory data."""
import html
import json
import zipfile

NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'

def row(number, order=None, quantity='60', **changes):
    return {'row':number,'workOrder':order or f'6012{number:05d}','materialCode':'220123456','description':'Test model','quantity':quantity,**changes}

def workbook(path, profile, records):
    sheet='Scan Mould' if profile=='station1' else 'PAINT IAM'
    columns={'workOrder':'E','materialCode':'C','description':'F','quantity':'D'} if profile=='station1' else {'workOrder':'D','materialCode':'E','description':'F','quantity':'G'}
    xml=[]
    for record in records:
        number=record['row'];cells=[]
        for key,column in columns.items():
            value=record.get(key)
            if value is not None and value!='':
                cells.append(f'<c r="{column}{number}" t="inlineStr"><is><t>{html.escape(str(value))}</t></is></c>')
        if record.get('ancillary'):
            cells.append(f'<c r="A{number}" t="inlineStr"><is><t>{html.escape(record["ancillary"])}</t></is></c>')
        xml.append(f'<row r="{number}">{"".join(cells)}</row>')
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('xl/workbook.xml',f'<workbook xmlns="{NS}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr('xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{NS}"><sheetData>{"".join(xml)}</sheetData></worksheet>')

def sources(root):
    paths={profile:root/(profile+'.xlsx') for profile in ('station1','paint')}
    config=root/'excel-sources.json'
    config.write_text(json.dumps({key:str(value) for key,value in paths.items()}),encoding='utf-8')
    return paths,config
