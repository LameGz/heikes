declare module "echarts" {
  export interface ECharts {
    setOption(option: Record<string, unknown>, notMerge?: boolean): void;
    resize(): void;
    dispose(): void;
    on(eventName: string, handler: (params: unknown) => void): void;
    dispatchAction(payload: Record<string, unknown>): void;
  }

  export function init(
    dom: HTMLElement,
    theme?: string | object | null,
    opts?: Record<string, unknown>
  ): ECharts;
}
