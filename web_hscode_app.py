
import re
import io
from flask import Flask, render_template, request, send_file, session
import pandas as pd

# --- Flask App Initialization ---
app = Flask(__name__)
# セッション機能を使うためにSECRET_KEYを設定します
app.config['SECRET_KEY'] = 'your-secret-key-for-hs-code-app'

# --- Core Analysis Logic (from batch_hscode_app.py) ---
def analyze_item_name(item_name):
    """
    商品名を解析し、HSコードの候補または必要な質問を返す。
    戻り値: (判定結果/質問, 分類)
    分類: 'completed', 'needs_info', 'error'
    """
    item_name_lower = item_name.lower()

    is_washing_machine = '洗濯機' in item_name
    is_dryer = '乾燥機' in item_name
    is_generic_part = '汎用' in item_name
    is_dedicated_part = '専用' in item_name
    part_keywords = ['部品', 'パーツ', 'モーター', 'ベルト', 'ポンプ', 'パッキン', '基板', 'ドア']
    is_part_by_keyword = any(kw in item_name for kw in part_keywords)

    if is_generic_part or is_dedicated_part or is_part_by_keyword:
        if is_generic_part:
            return "汎用部品のため、その部品自体のHSコード(例: モーターなら8501)を別途ご確認ください。", 'completed'
        if is_dedicated_part:
            if is_washing_machine:
                return "HSコードの候補は 8450.90 です。（洗濯機の専用部分品）", 'completed'
            elif is_dryer:
                return "HSコードの候補は 8451.90 です。（乾燥機の専用部分品）", 'completed'
            else:
                return f"「{item_name}」は、何の機械の専用部品ですか？（洗濯機/乾燥機）", 'needs_info'
        if is_part_by_keyword:
            return f"「{item_name}」は、専用部品ですか？汎用部品ですか？ また、何の機械の部品ですか？", 'needs_info'

    if is_washing_machine or is_dryer:
        capacity_match = re.search(r'(\d+\.?\d*)\s*kg', item_name_lower)
        if capacity_match:
            capacity = float(capacity_match.group(1))
            if is_washing_machine:
                code = '8450.20' if capacity > 10 else '8450.1x台'
                return f"HSコードの候補は {code} です。（洗濯容量 {capacity}kg）", 'completed'
            if is_dryer:
                code = '8451.29' if capacity > 10 else '8451.21'
                return f"HSコードの候補は {code} です。（乾燥容量 {capacity}kg）", 'completed'
        else:
            return f"「{item_name}」の容量(kg)を教えてください。", 'needs_info'

    return f"「{item_name}」は、洗濯機/乾燥機/部品のうちどれですか？詳細な情報（容量、専用/汎用など）も教えてください。", 'needs_info'

# --- Flask Routes ---
@app.route('/', methods=['GET'])
def index():
    """トップページを表示"""
    return render_template('index.html')

@app.route('/process', methods=['POST'])
def process_items():
    """商品名リストを処理し、結果を表示"""
    item_list_raw = request.form.get('item_list', '')
    items = [line.strip() for line in item_list_raw.splitlines() if line.strip()]

    if not items:
        return render_template('index.html') # 何も入力がなければトップへ

    results_data = []
    completed_display = []
    needs_info_display = []

    for item in items:
        result_text, category = analyze_item_name(item)
        results_data.append({'商品名': item, '判定結果/質問': result_text})
        if category == 'completed':
            completed_display.append(f"{item}: {result_text}")
        else:
            needs_info_display.append(result_text)

    # --- Excelファイルの生成 ---
    df = pd.DataFrame(results_data)
    output = io.BytesIO()
    df.to_excel(output, index=False, sheet_name='HSコード判定結果')
    output.seek(0)
    
    # 生成したExcelデータをセッションに保存
    session['excel_data'] = output.getvalue()

    return render_template('results.html', completed=completed_display, needs_info=needs_info_display)

@app.route('/download')
def download_excel():
    """セッションからExcelデータを読み込み、ダウンロードさせる"""
    excel_data = session.get('excel_data', None)
    if not excel_data:
        return "ダウンロードデータが見つかりません。再度、商品名を入力して判定を実行してください。", 404

    # メモリ上のデータからファイルを送信
    return send_file(
        io.BytesIO(excel_data),
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='hs_code_results.xlsx'
    )

# --- Run the App ---
if __name__ == '__main__':
    # debug=Trueにすると、コードの変更が即座に反映され、デバッグが容易になります
    app.run(debug=True)
