import React, { useState } from 'react';
import axios from 'axios';
import './App.css';

const BACKEND_URL =
  process.env.REACT_APP_BACKEND_URL || 'http://localhost:5000/api';

const LANGUAGES = [
  { value: 'python', label: 'Python', extension: '.py' },
  { value: 'cpp', label: 'C++', extension: '.cpp' },
  { value: 'java', label: 'Java', extension: '.java' },
  { value: 'javascript', label: 'JavaScript', extension: '.js' },
];

const DEFAULT_CODE = {
  python: 'print("Hello, World!")',
  cpp: '#include <iostream>\nusing namespace std;\n\nint main() {\n    cout << "Hello, World!" << endl;\n    return 0;\n}',
  java: 'public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hello, World!");\n    }\n}',
  javascript: 'console.log("Hello, World!");',
};

function App() {
  const [code, setCode] = useState(DEFAULT_CODE.python);
  const [language, setLanguage] = useState('python');
  const [stdin, setStdin] = useState('');
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [submissionId, setSubmissionId] = useState(null);
  const [activeTab, setActiveTab] = useState('run');

  //  Handle language change
  const handleLanguageChange = (newLanguage) => {
    setLanguage(newLanguage);
    setCode(DEFAULT_CODE[newLanguage] || '');
    setResult(null);
  };

  //  Submit code for execution
  const handleSubmit = async () => {
    if (!code.trim()) {
      alert('Please enter some code to execute');
      return;
    }

    setLoading(true);
    setResult(null);

    try {
      const response = await axios.post(`${BACKEND_URL}/submit`, {
        code,
        language,
        stdin,
      });

      const { submission_id } = response.data;
      setSubmissionId(submission_id);
      pollResult(submission_id);
    } catch (error) {
      setLoading(false);
      setResult({
        verdict: 'ERROR',
        stderr: 'Failed to submit code: ' + error.message,
        stdout: '',
        time_ms: 0,
      });
    }
  };

  //  Fetch summary
  const fetchSummary = async (codeToAnalyze, lang) => {
    try {
      const resp = await axios.post(`${BACKEND_URL}/summarize`, {
        code: codeToAnalyze,
        language: lang,
      });
      return resp.data || {};
    } catch (err) {
      console.error('fetchSummary error:', err?.message || err);
      return {
        summary: `Summary failed: ${err?.message || 'unknown'}`,
        safety_score: 0,
      };
    }
  };

  //  Poll result then auto-fetch summary
  const pollResult = async (id) => {
    try {
      const response = await axios.get(`${BACKEND_URL}/status/${id}`);
      const data = response.data;

      if (data.status === 'PENDING') {
        setTimeout(() => pollResult(id), 1000);
      } else {
        setLoading(false);
        const finalResult = {
          ...data.result,
          time_ms: data.result.execution_time,
        };

        setResult(finalResult);

        if (finalResult.verdict === 'OK' && code.trim()) {
          try {
            const summaryData = await fetchSummary(code, language);
            setResult((prev) => ({
              ...prev,
              summary: summaryData.summary,
              safety_score: summaryData.safety_score,
            }));
          } catch (summaryError) {
            console.error('Auto summary failed:', summaryError);
          }
        }
      }
    } catch (error) {
      setLoading(false);
      setResult({
        verdict: 'ERROR',
        stderr: 'Failed to get result: ' + error.message,
        stdout: '',
        time_ms: 0,
      });
    }
  };

  //  Manual summarizer
  const handleSummarize = async () => {
    if (!code.trim()) {
      alert('Please enter some code to analyze');
      return;
    }

    setLoading(true);
    setResult(null);

    try {
      const response = await axios.post(`${BACKEND_URL}/summarize`, {
        code,
        language,
      });
      setResult(response.data);
    } catch (error) {
      setResult({
        summary: 'Error while summarizing: ' + error.message,
        safety_score: 0,
      });
    } finally {
      setLoading(false);
    }
  };

  //  Highlight dangerous and safe terms in summary
  const highlightSummary = (text) => {
    if (!text) return '';

    const replacements = {
      'undefined behavior': '<span class="dangerous">undefined behavior</span>',
      'memory leak': '<span class="dangerous">memory leak</span>',
      'heap corruption': '<span class="dangerous">heap corruption</span>',
      'vulnerability': '<span class="dangerous">vulnerability</span>',
      'unsafe': '<span class="dangerous">unsafe</span>',
      'secure': '<span class="safe">secure</span>',
      'danger': '<span class="dangerous">danger</span>',
      'exploit': '<span class="dangerous">exploit</span>',
      'warning': '<span class="warning">warning</span>',
      'eval': '<span class="dangerous">eval</span>',
      'exec': '<span class="dangerous">exec</span>',
      'system': '<span class="dangerous">system</span>',
      'os.system': '<span class="dangerous">os.system</span>',
      'rm -rf': '<span class="dangerous">rm -rf</span>',
      'subprocess': '<span class="dangerous">subprocess</span>',
    };

    let formatted = text;
    for (const [word, html] of Object.entries(replacements)) {
      const regex = new RegExp(word, 'gi');
      formatted = formatted.replace(regex, html);
    }
    return formatted;
  };

  //  Verdict color
  const getVerdictColor = (verdict) => {
    switch (verdict) {
      case 'OK':
        return '#28a745';
      case 'TLE':
        return '#ffc107';
      case 'MLE':
        return '#fd7e14';
      case 'RUNTIME_ERROR':
        return '#dc3545';
      case 'COMPILATION_ERROR':
        return '#6f42c1';
      default:
        return '#6c757d';
    }
  };

  const clearCode = () => {
    setCode('');
    setResult(null);
  };

  const loadExample = () => {
    setCode(DEFAULT_CODE[language]);
    setResult(null);
  };

  return (
    <div className="App">
      <header className="App-header">
        <h1>🛡️ SecureBox - Secure Code Execution</h1>
        <p>Run your code safely in a sandboxed environment</p>
      </header>

      <main className="main-content">
        {/* 🌟 Tabs */}
        <div className="tab-buttons">
          <button
            className={`tab-button ${activeTab === 'run' ? 'active' : ''}`}
            onClick={() => setActiveTab('run')}
          >
            ▶️ Run Code
          </button>
          <button
            className={`tab-button ${activeTab === 'summarizer' ? 'active' : ''}`}
            onClick={() => setActiveTab('summarizer')}
          >
            🔍 Code Summarizer
          </button>
        </div>

        {/*  Run Code Section */}
        {activeTab === 'run' && (
          <>
            <div className="code-section">
              <div className="controls">
                <div className="language-selector">
                  <label htmlFor="language">Language:</label>
                  <select
                    id="language"
                    value={language}
                    onChange={(e) => handleLanguageChange(e.target.value)}
                    className="language-dropdown"
                  >
                    {LANGUAGES.map((lang) => (
                      <option key={lang.value} value={lang.value}>
                        {lang.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="action-buttons">
                  <button onClick={loadExample} className="btn btn-secondary">
                    Load Example
                  </button>
                  <button onClick={clearCode} className="btn btn-secondary">
                    Clear
                  </button>
                  <button
                    onClick={handleSubmit}
                    disabled={loading}
                    className="btn btn-primary"
                  >
                    {loading ? '⏳ Running...' : '▶️ Run Code'}
                  </button>
                </div>
              </div>

              <div className="editor-container">
                <textarea
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  placeholder={`Enter your ${LANGUAGES.find(
                    (l) => l.value === language
                  )?.label} code here...`}
                  className="code-editor"
                  spellCheck="false"
                />
              </div>

              <div className="stdin-container">
                <label htmlFor="stdin">Standard Input (optional):</label>
                <textarea
                  id="stdin"
                  value={stdin}
                  onChange={(e) => setStdin(e.target.value)}
                  placeholder="Enter input for your program..."
                  className="stdin-input"
                  rows="3"
                />
              </div>
            </div>

            {/*  Result Display */}
            {result && (
              <div className="result-section">
                <div className="result-header">
                  <h3>Execution Result</h3>
                  <div
                    className="verdict-badge"
                    style={{ backgroundColor: getVerdictColor(result.verdict) }}
                  >
                    {result.verdict}
                  </div>
                  {result.time_ms !== undefined && (
                    <div className="time-badge">⏱️ {result.time_ms}ms</div>
                  )}
                </div>

                {result.stdout && (
                  <div className="output-container">
                    <h4>📤 Standard Output:</h4>
                    <pre className="output stdout">{result.stdout}</pre>
                  </div>
                )}

                {result.stderr && (
                  <div className="output-container">
                    <h4>❌ Standard Error:</h4>
                    <pre className="output stderr">{result.stderr}</pre>
                  </div>
                )}

                {!result.stdout &&
                  !result.stderr &&
                  result.verdict === 'OK' && (
                    <div className="output-container">
                      <p className="no-output">
                        ✅ Program executed successfully with no output
                      </p>
                    </div>
                  )}

                {/*  Summary + Safety Score */}
                {result.summary && (
                  <div className="summary-result">
                    <h3>🧠 Code Summary</h3>
                    <p
                      dangerouslySetInnerHTML={{
                        __html: highlightSummary(result.summary),
                      }}
                    />

                    <h3>🛡️ Safety Score</h3>
                    <div className="safety-bar">
                      <div
                        className="safety-progress"
                        style={{
                          width: `${result.safety_score || 0}%`,
                          backgroundColor:
                            result.safety_score > 80
                              ? '#28a745'
                              : result.safety_score > 50
                              ? '#ffc107'
                              : '#dc3545',
                        }}
                      ></div>
                    </div>
                    <p>Score: {result.safety_score || 0}/100</p>
                  </div>
                )}
              </div>
            )}

            {loading && (
              <div className="loading-section">
                <div className="loading-spinner"></div>
                <p>Executing your code safely in sandbox...</p>
              </div>
            )}
          </>
        )}

        {/*  Code Summarizer Tab */}
        {activeTab === 'summarizer' && (
          <div className="summarizer-section">
            <h2>🧩 Code Summarizer & Safety Analyzer</h2>
            <textarea
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="Paste or type your code here..."
              className="code-editor"
              spellCheck="false"
            />
            <button
              onClick={handleSummarize}
              className="btn btn-primary"
              disabled={loading}
            >
              {loading ? '🔍 Analyzing...' : '✨ Summarize & Analyze'}
            </button>

            {result && result.summary && (
              <div className="summary-result">
                <h3>🧠 Code Summary</h3>
                <p
                  dangerouslySetInnerHTML={{
                    __html: highlightSummary(result.summary),
                  }}
                />

                <h3>🛡️ Safety Score</h3>
                <div className="safety-bar">
                  <div
                    className="safety-progress"
                    style={{
                      width: `${result.safety_score || 0}%`,
                      backgroundColor:
                        result.safety_score > 80
                          ? '#28a745'
                          : result.safety_score > 50
                          ? '#ffc107'
                          : '#dc3545',
                    }}
                  ></div>
                </div>
                <p>Score: {result.safety_score || 0}/100</p>
              </div>
            )}
          </div>
        )}
      </main>

      <footer className="App-footer">
        <p>Powered by React + Flask + Sandbox 🧩</p>
      </footer>
    </div>
  );
}

export default App;

