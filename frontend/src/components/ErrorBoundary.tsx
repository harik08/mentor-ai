import React from 'react';

interface ErrorBoundaryState {
    hasError: boolean;
    message: string;
}

export class ErrorBoundary extends React.Component<React.PropsWithChildren, ErrorBoundaryState> {
    constructor(props: React.PropsWithChildren) {
        super(props);
        this.state = { hasError: false, message: '' };
    }

    static getDerivedStateFromError(error: Error): ErrorBoundaryState {
        return {
            hasError: true,
            message: error.message || 'Unexpected error in the application.',
        };
    }

    componentDidCatch(error: Error, info: React.ErrorInfo) {
        console.error('Unhandled UI error:', error, info);
    }

    handleReload = () => {
        window.location.reload();
    };

    render() {
        if (this.state.hasError) {
            return (
                <div className="app-error-boundary" role="alert" aria-live="assertive">
                    <h1>Something went wrong</h1>
                    <p>{this.state.message}</p>
                    <button type="button" onClick={this.handleReload}>Reload app</button>
                </div>
            );
        }

        return this.props.children;
    }
}
