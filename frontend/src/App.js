import React, { useState, useEffect } from 'react';
import { ethers } from 'ethers';
import axios from 'axios';
import './App.css';

const CONTRACT_ADDRESS = "0xf18f4162104dea88b112298d1926bb18eee387cb";

const CONTRACT_ABI = [
  "function registerDocument(bytes32 _documentHash, string memory _documentType, uint8 _aiConfidence, string memory _ipfsHash) external",
  "function verifyDocument(bytes32 _documentHash) external view returns (tuple(address owner, string documentType, uint256 timestamp, uint8 aiConfidence, bool verified, string ipfsHash))",
  "function getUserDocuments(address _user) external view returns (bytes32[] memory)",
  "function isDocumentValid(bytes32 _documentHash) external view returns (bool exists, bool verified, uint8 confidence)",
  "event DocumentRegistered(bytes32 indexed documentHash, address indexed owner, uint8 confidence, string documentType)"
];

function App() {
  const [provider, setProvider] = useState(null);
  const [signer, setSigner] = useState(null);
  const [contract, setContract] = useState(null);
  const [account, setAccount] = useState('');
  const [isConnected, setIsConnected] = useState(false);
  
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [verificationResult, setVerificationResult] = useState(null);
  const [userDocuments, setUserDocuments] = useState([]);
  
  // Network check
  const [networkError, setNetworkError] = useState('');

  useEffect(() => {
    checkWalletConnection();
  }, []);

  const checkWalletConnection = async () => {
    if (window.ethereum) {
      try {
        const web3Provider = new ethers.BrowserProvider(window.ethereum);
        setProvider(web3Provider);
        
        const accounts = await web3Provider.listAccounts();
        if (accounts.length > 0) {
          await connectWallet();
        }
      } catch (error) {
        console.error('Error checking wallet connection:', error);
      }
    }
  };

  const connectWallet = async () => {
    try {
      if (!window.ethereum) {
        alert('Please install MetaMask!');
        return;
      }

      const web3Provider = new ethers.BrowserProvider(window.ethereum);
      await web3Provider.send("eth_requestAccounts", []);
      
      const userSigner = await web3Provider.getSigner();
      const userAddress = await userSigner.getAddress();
      
      // Check network (11155111 = Sepolia)
      const network = await web3Provider.getNetwork();
      if (network.chainId !== 11155111n) {
        setNetworkError('Please switch to Sepolia testnet');
        return;
      }
      
      setProvider(web3Provider);
      setSigner(userSigner);
      setAccount(userAddress);
      setIsConnected(true);
      setNetworkError('');
      
      // Initialize contract
      if (CONTRACT_ADDRESS !== "YOUR_CONTRACT_ADDRESS_HERE") {
        const contractInstance = new ethers.Contract(CONTRACT_ADDRESS, CONTRACT_ABI, userSigner);
        setContract(contractInstance);
        await loadUserDocuments(contractInstance, userAddress);
      }
      
    } catch (error) {
      console.error('Error connecting wallet:', error);
      alert('Failed to connect wallet');
    }
  };

  const loadUserDocuments = async (contractInstance, userAddress) => {
    try {
      const documents = await contractInstance.getUserDocuments(userAddress);
      setUserDocuments(documents);
    } catch (error) {
      console.error('Error loading user documents:', error);
    }
  };

  const handleFileChange = (event) => {
    const selectedFile = event.target.files[0];
    if (selectedFile) {
      // Check file type
      const allowedTypes = ['image/jpeg', 'image/jpg', 'image/png', 'application/pdf'];
      if (!allowedTypes.includes(selectedFile.type)) {
        alert('Please upload only JPG, PNG, or PDF files');
        return;
      }
      
      // Check file size (max 16MB)
      if (selectedFile.size > 16 * 1024 * 1024) {
        alert('File size must be less than 16MB');
        return;
      }
      
      setFile(selectedFile);
      setVerificationResult(null);
    }
  };

  const verifyDocument = async () => {
    if (!file) {
      alert('Please select a file first');
      return;
    }

    setUploading(true);
    setVerificationResult(null);

    try {
      // Step 1: Send to AI backend for verification
      const formData = new FormData();
      formData.append('document', file);

      const aiResponse = await axios.post('http://localhost:5000/verify', formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
        timeout: 3000000, // 30 seconds timeout
      });

      const aiResult = aiResponse.data;
      console.log('AI Verification Result:', aiResult);

      // Step 2: If AI confidence is high enough, store on blockchain
      if (aiResult.confidence >= 80 && contract) {
        try {
          const documentHash = `0x${aiResult.hash}`;
          const documentType = file.type;
          const aiConfidence = Math.round(aiResult.confidence);
          const ipfsHash = ""; // You can integrate IPFS later
          
          console.log('Storing on blockchain...', {
            documentHash,
            documentType,
            aiConfidence
          });

          const tx = await contract.registerDocument(
            documentHash,
            documentType,
            aiConfidence,
            ipfsHash
          );

          const receipt = await tx.wait();
          console.log('Transaction confirmed:', receipt);

          setVerificationResult({
            ...aiResult,
            stored: true,
            txHash: receipt.hash,
            blockNumber: receipt.blockNumber
          });

          // Reload user documents
          await loadUserDocuments(contract, account);

        } catch (blockchainError) {
          console.error('Blockchain error:', blockchainError);
          setVerificationResult({
            ...aiResult,
            stored: false,
            error: blockchainError.message || 'Failed to store on blockchain'
          });
        }
      } else {
        setVerificationResult({
          ...aiResult,
          stored: false,
          reason: aiResult.confidence < 80 ? 'AI confidence below threshold' : 'Contract not connected'
        });
      }

    } catch (error) {
      console.error('Verification error:', error);
      setVerificationResult({
        error: error.response?.data?.error || error.message || 'Verification failed',
        stored: false
      });
    } finally {
      setUploading(false);
    }
  };

  const checkDocumentOnChain = async (documentHash) => {
    if (!contract) return;
    
    try {
      const result = await contract.isDocumentValid(`0x${documentHash}`);
      console.log('Blockchain verification:', result);
      return result;
    } catch (error) {
      console.error('Error checking document on chain:', error);
      return null;
    }
  };

  return (
    <div className="App">
      <header className="app-header">
        <h1>🔐 AI + Blockchain Document Verification</h1>
        <p>Secure document verification using AI analysis and blockchain storage</p>
      </header>

      <main className="main-content">
        {/* Wallet Connection */}
        <div className="wallet-section">
          {!isConnected ? (
            <button onClick={connectWallet} className="connect-btn">
              Connect Wallet
            </button>
          ) : (
            <div className="wallet-info">
              <p>✅ Connected: {account.slice(0, 6)}...{account.slice(-4)}</p>
              {networkError && <p className="error">{networkError}</p>}
            </div>
          )}
        </div>

        {/* Document Upload */}
        <div className="upload-section">
          <h2>📄 Upload Document for Verification</h2>
          
          <div className="file-input-wrapper">
            <input
              type="file"
              accept=".jpg,.jpeg,.png,.pdf"
              onChange={handleFileChange}
              disabled={uploading}
              id="file-input"
            />
            <label htmlFor="file-input" className="file-input-label">
              {file ? file.name : 'Choose file (JPG, PNG, PDF)'}
            </label>
          </div>

          <button
            onClick={verifyDocument}
            disabled={!file || uploading || !isConnected}
            className="verify-btn"
          >
            {uploading ? '🔄 Verifying...' : '🔍 Verify Document'}
          </button>
        </div>

        {/* Verification Results */}
        {verificationResult && (
          <div className="results-section">
            <h2>📊 Verification Results</h2>
            
            <div className="result-card">
              {verificationResult.error ? (
                <div className="error-result">
                  <h3>❌ Verification Failed</h3>
                  <p>{verificationResult.error}</p>
                </div>
              ) : (
                <div className="success-result">
                  <h3>✅ Verification Complete</h3>
                  
                  <div className="result-details">
                    <div className="detail-item">
                      <strong>AI Confidence:</strong>
                      <span className={`confidence ${verificationResult.confidence >= 80 ? 'high' : 'low'}`}>
                        {verificationResult.confidence}%
                      </span>
                    </div>
                    
                    <div className="detail-item">
                      <strong>Document Hash:</strong>
                      <span className="hash">{verificationResult.hash?.slice(0, 16)}...</span>
                    </div>
                    
                    <div className="detail-item">
                      <strong>Tamper Detection:</strong>
                      <span className={verificationResult.tamper_detected ? 'tampered' : 'clean'}>
                        {verificationResult.tamper_detected ? '⚠️ Detected' : '✅ Clean'}
                      </span>
                    </div>
                    
                    <div className="detail-item">
                      <strong>Blockchain Storage:</strong>
                      <span className={verificationResult.stored ? 'stored' : 'not-stored'}>
                        {verificationResult.stored ? '✅ Stored' : '❌ Not Stored'}
                      </span>
                    </div>
                    
                    {verificationResult.txHash && (
                      <div className="detail-item">
                        <strong>Transaction Hash:</strong>
                        <a 
                          href={`https://sepolia.etherscan.io/tx/${verificationResult.txHash}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="tx-link"
                        >
                          View on Etherscan
                        </a>
                      </div>
                    )}
                    
                    {verificationResult.extracted_text && (
                      <div className="detail-item">
                        <strong>Extracted Text:</strong>
                        <p className="extracted-text">{verificationResult.extracted_text}</p>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* User Documents */}
        {isConnected && userDocuments.length > 0 && (
          <div className="documents-section">
            <h2>📚 Your Verified Documents</h2>
            <div className="documents-list">
              {userDocuments.map((docHash, index) => (
                <div key={index} className="document-item">
                  <span className="doc-hash">{docHash.slice(0, 10)}...{docHash.slice(-8)}</span>
                  <button 
                    onClick={() => checkDocumentOnChain(docHash.slice(2))}
                    className="check-btn"
                  >
                    Check Status
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>

      <footer className="app-footer">
        <p>Built with React + Ethers.js + Flask + OpenCV</p>
      </footer>
    </div>
  );
}

export default App;
